"""
Parameter-sharing multi-agent RL environment.

Design:
- one PPO policy is shared by all vehicles;
- each environment step corresponds to the current vehicle making one decision;
- after all idle vehicles have acted once, the world advances by one simulation
  tick and the next decision round begins.

This gives us a genuine multi-agent training flow while still keeping a Gym
interface compatible with Stable-Baselines3.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import gymnasium as gym
import numpy as np
from gymnasium import spaces

import config
from evaluation.scoring import calculate_total_score
from models.task import Task, TaskStatus
from models.vehicle import Vehicle, VehicleStatus
from simulation.engine import SimulationEngine


class LogisticsEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(
        self,
        scale: str = "medium",
        map_path: str = None,
        map_profile: str = "default",
        scenario_path: str = None,
    ):
        super().__init__()
        self.scale = scale
        self.map_path = map_path
        self.map_profile = map_profile
        self.scenario_path = scenario_path
        self.s_config = config.SCALES[scale]
        self.top_tasks = config.RL_TOP_TASKS
        self.top_stations = config.RL_TOP_STATIONS
        self.action_count = 1 + self.top_tasks + self.top_stations + 1

        self.global_dim = 10
        self.vehicle_dim = 10
        self.task_feat_dim = 7
        self.station_feat_dim = 6
        self.obs_dim = (
            self.global_dim
            + self.vehicle_dim
            + self.top_tasks * self.task_feat_dim
            + self.top_stations * self.station_feat_dim
            + self.action_count
        )

        self.action_space = spaces.Discrete(self.action_count)
        self.observation_space = spaces.Box(
            low=-1.0,
            high=1.0,
            shape=(self.obs_dim,),
            dtype=np.float32,
        )

        self.engine: Optional[SimulationEngine] = None
        self.rng = np.random.default_rng(config.RANDOM_SEED)

        # Multi-agent control is converted into a Gym-friendly sequential
        # decision process:
        # 1. put all currently idle vehicles into a decision queue;
        # 2. let them act one by one with the shared policy;
        # 3. once the round ends, advance the world by one simulation tick.
        self.decision_queue: List[int] = []
        self.active_vehicle_id: Optional[int] = None
        self.current_task_candidates: List[Task] = []
        self.current_station_candidates: List[int] = []
        self.current_action_mask = np.zeros(self.action_count, dtype=np.float32)
        self.remaining_task_budget = 0
        self.episode_generated_tasks = 0
        self.total_task_budget = int(self.s_config["num_tasks"])
        self.last_public_metrics: Dict = {}
        self.last_completed_count = 0
        self.last_failed_count = 0
        self.last_completion_rate = 0.0
        self.decisions_in_round = 0
        self.stagnation_ticks = 0

    def _build_engine(self, seed: Optional[int] = None):
        # The number of tasks is controlled at the episode level, while the
        # exact release time remains dynamic.  This keeps scale difficulty
        # comparable across random maps.
        if seed is None:
            seed = int(self.rng.integers(0, 10_000_000))
        rate = self.s_config["num_tasks"] / max(self.s_config["duration"] / config.TIME_STEP, 1.0)
        self.engine = SimulationEngine(
            num_vehicles=self.s_config["num_vehicles"],
            num_stations=self.s_config["num_stations"],
            duration=self.s_config["duration"],
            random_seed=seed,
            task_generation_rate=rate,
            map_path=self.map_path,
            map_profile=self.map_profile,
            scenario_path=self.scenario_path,
        )
        if getattr(self.engine, "scenario_payload", None):
            self.total_task_budget = int(self.engine.scenario_payload.get("task_count", len(self.engine.scenario_tasks)))
        else:
            self.total_task_budget = int(self.s_config["num_tasks"])
        self.remaining_task_budget = int(self.total_task_budget)
        self.episode_generated_tasks = 0

    def _public_tasks(self) -> List[Task]:
        # Shadow tasks are internal helper pieces created by cooperative task
        # splitting.  Reports and RL rewards should only count public parent
        # tasks, otherwise one large task would be counted multiple times.
        return [task for task in self.engine.all_tasks if task.parent_id is None]

    def _release_episode_tasks(self, initial: bool = False):
        """
        Release a portion of the total task budget into the running episode.

        Initial release prevents the world from starting empty.
        Later releases use a Poisson draw so the agent faces realistic dynamic
        arrivals instead of perfectly regular task streams.
        """

        if self.remaining_task_budget <= 0:
            return

        if getattr(self.engine, "scenario_payload", None):
            self.engine._release_new_tasks()
            self.episode_generated_tasks = len(self._public_tasks())
            self.remaining_task_budget = max(0, int(self.total_task_budget) - self.episode_generated_tasks)
            return

        if initial:
            count = min(self.remaining_task_budget, max(2, self.s_config["num_vehicles"] // 2))
        else:
            # 小白说明：
            # 之前只要还有任务预算，就可能每个 tick 至少释放 1 个任务。
            # large 的任务会在前几小时全部出现，动画看起来不像 24h。
            # 现在按“当前时间 / 总时长”的进度释放，让任务自然铺满整段仿真。
            progress = min(max(self.engine.current_time / max(self.engine.duration, 1.0), 0.0), 1.0)
            target_generated = int(np.floor(progress * self.s_config["num_tasks"]))
            if self.engine.current_time + self.engine.time_step >= self.engine.duration:
                target_generated = self.s_config["num_tasks"]
            count = max(0, target_generated - self.episode_generated_tasks)
            count = min(count, self.remaining_task_budget)

        if count <= 0:
            return
        self.engine.bootstrap_tasks(count)
        self.remaining_task_budget -= count
        self.episode_generated_tasks += count

    def _prepare_decision_round(self):
        # Vehicles returning to the depot can reload before competing for new
        # tasks.  This keeps the depot meaningful and avoids long-term cargo
        # starvation after several missions.
        for vehicle in self.engine.vehicles:
            if vehicle.status == VehicleStatus.IDLE and vehicle.current_position == self.engine.graph.depot_id:
                vehicle.refill_cargo()

        # Expand overweight tasks before action selection so the policy sees
        # the actual executable task units of this round.
        self.engine._expand_cooperative_tasks()
        self.decision_queue = [
            vehicle.id
            for vehicle in self.engine.vehicles
            if vehicle.status == VehicleStatus.IDLE
        ]
        # Low-battery vehicles act first.  This is not giving them extra power;
        # it simply ensures energy-critical decisions are made before the world
        # advances again.
        self.decision_queue.sort(
            key=lambda vid: (
                self.engine.vehicles[vid].current_battery,
                self.engine.vehicles[vid].current_load,
            )
        )
        self.decisions_in_round = 0
        self._advance_to_next_vehicle()

    def _advance_to_next_vehicle(self):
        while self.decision_queue:
            vid = self.decision_queue.pop(0)
            vehicle = self.engine.vehicles[vid]
            if vehicle.status == VehicleStatus.IDLE:
                self.active_vehicle_id = vid
                return
        self.active_vehicle_id = None

    def _relative_position(self, from_node: int, to_node: int) -> Tuple[float, float]:
        fx, fy = self.engine.graph.get_node_position(from_node)
        tx, ty = self.engine.graph.get_node_position(to_node)
        scale = max(self.engine.graph.city_size, 1.0)
        return (tx - fx) / scale, (ty - fy) / scale

    def _task_priority(self, vehicle: Vehicle, task: Task) -> float:
        # Candidate ranking is only used to build a compact action set for RL.
        # Final choice is still made by the policy network, not by this score.
        feasible, _, _ = vehicle.can_fulfill_mission(task, self.engine.graph, self.engine.stations)
        if not feasible:
            return -1e6
        path = self.engine.graph.find_shortest_path(vehicle.current_position, task.location_node)
        if not path:
            return -1e6
        urgency = 1.0 - min(task.get_time_remaining(self.engine.current_time) / config.MAX_TASK_DEADLINE_BUFFER, 1.0)
        weight_ratio = min(task.weight / max(vehicle.max_capacity, 1e-6), 2.0)
        return 2.5 * urgency + 1.5 * weight_ratio - 0.02 * path["travel_time"]

    def _build_task_candidates(self, vehicle: Vehicle) -> List[Task]:
        pending = [task for task in self.engine.all_tasks if task.status == TaskStatus.PENDING]
        ranked = sorted(pending, key=lambda task: self._task_priority(vehicle, task), reverse=True)
        return ranked[: self.top_tasks]

    def _build_station_candidates(self, vehicle: Vehicle) -> List[int]:
        scores = []
        need_charge = max(0.0, vehicle.max_battery - vehicle.current_battery)
        for node_id, station in self.engine.stations.items():
            distance = self.engine.graph.get_distance(vehicle.current_position, node_id)
            if not vehicle.has_enough_battery(distance):
                continue
            cost, total_time = vehicle.get_charging_cost(
                self.engine.graph,
                station,
                self.engine.current_time,
                need_charge,
            )
            scores.append((cost + 0.1 * total_time, node_id))
        scores.sort(key=lambda item: item[0])
        return [node_id for _, node_id in scores[: self.top_stations]]

    def _build_action_mask(self, vehicle: Vehicle, tasks: List[Task], stations: List[int]) -> np.ndarray:
        # SB3 PPO does not natively support invalid-action masking in the loss,
        # but exposing the mask in the observation still helps the policy learn
        # which options are currently executable.
        mask = np.zeros(self.action_count, dtype=np.float32)
        mask[config.RL_ACTION_WAIT] = 1.0
        for idx, task in enumerate(tasks):
            feasible, _, _ = vehicle.can_fulfill_mission(task, self.engine.graph, self.engine.stations)
            if feasible:
                mask[1 + idx] = 1.0
        offset = 1 + self.top_tasks
        for idx, node_id in enumerate(stations):
            distance = self.engine.graph.get_distance(vehicle.current_position, node_id)
            if vehicle.has_enough_battery(distance):
                mask[offset + idx] = 1.0
        if vehicle.current_position != self.engine.graph.depot_id:
            mask[config.RL_ACTION_RETURN] = 1.0
        return mask

    def _get_obs(self) -> np.ndarray:
        if self.active_vehicle_id is None:
            return np.zeros(self.obs_dim, dtype=np.float32)

        vehicle = self.engine.vehicles[self.active_vehicle_id]
        self.current_task_candidates = self._build_task_candidates(vehicle)
        self.current_station_candidates = self._build_station_candidates(vehicle)
        self.current_action_mask = self._build_action_mask(
            vehicle,
            self.current_task_candidates,
            self.current_station_candidates,
        )

        public_tasks = self._public_tasks()
        pending_public = [task for task in public_tasks if task.status == TaskStatus.PENDING]
        urgent_public = [
            task for task in pending_public if task.get_time_remaining(self.engine.current_time) <= 30.0
        ]

        avg_queue = 0.0
        avg_price = 0.0
        if self.engine.stations:
            avg_queue = float(np.mean([
                station.get_load_factor(self.engine.current_time) for station in self.engine.stations.values()
            ]))
            avg_price = float(np.mean([
                self.engine.graph.get_station_info(node_id).get("current_kwh_price", config.CHARGING_COST_PER_KWH)
                for node_id in self.engine.stations.keys()
            ]))

        # Observation block 1: global fleet / task / charging-system context.
        global_features = [
            self.engine.current_time / max(self.engine.duration, 1.0),
            min(len(pending_public) / max(config.MAX_PENDING_TASKS_OBS, 1.0), 1.0),
            len(urgent_public) / max(len(pending_public), 1),
            len([v for v in self.engine.vehicles if v.status == VehicleStatus.IDLE]) / max(len(self.engine.vehicles), 1),
            len([v for v in self.engine.vehicles if v.status == VehicleStatus.CHARGING]) / max(len(self.engine.vehicles), 1),
            avg_queue,
            min(avg_price / max(config.CHARGING_COST_PER_KWH * config.PRICE_MULTIPLIER_PEAK, 1e-6), 1.5),
            self.remaining_task_budget / max(self.total_task_budget, 1),
            self.s_config["num_vehicles"] / max(config.SCALES["large"]["num_vehicles"], 1),
            self.s_config["num_stations"] / max(config.SCALES["large"]["num_stations"], 1),
        ]

        vx, vy = self.engine.graph.get_node_position(vehicle.current_position)
        nearest_station, nearest_station_dist = self.engine.graph.find_nearest_station(vehicle.current_position)
        depot_dist = self.engine.graph.get_distance(vehicle.current_position, self.engine.graph.depot_id)
        # Observation block 2: active vehicle state.
        vehicle_features = [
            vehicle.current_battery / max(vehicle.max_battery, 1e-6),
            vehicle.current_load / max(vehicle.max_capacity, 1e-6),
            1.0 if vehicle.current_position == self.engine.graph.depot_id else 0.0,
            vx / max(self.engine.graph.city_size, 1.0),
            vy / max(self.engine.graph.city_size, 1.0),
            min(depot_dist / max(self.engine.graph.city_size * 2.0, 1.0), 1.0),
            min(nearest_station_dist / max(self.engine.graph.city_size * 2.0, 1.0), 1.0),
            1.0 if any(self.current_action_mask[1 : 1 + self.top_tasks] > 0.0) else 0.0,
            1.0 if nearest_station is not None else 0.0,
            vehicle.completed_tasks / max(self.s_config["num_tasks"], 1),
        ]

        # Observation block 3: top candidate tasks, encoded by relative and
        # graph-derived features instead of absolute node ids.
        task_features: List[float] = []
        for task in self.current_task_candidates:
            feasible, _, _ = vehicle.can_fulfill_mission(task, self.engine.graph, self.engine.stations)
            path = self.engine.graph.find_shortest_path(vehicle.current_position, task.location_node)
            distance = path["distance"] if path else self.engine.graph.city_size * 2.0
            travel_time = path["travel_time"] if path else self.engine.duration
            dx, dy = self._relative_position(vehicle.current_position, task.location_node)
            task_features.extend([
                1.0 if feasible else 0.0,
                min(distance / max(self.engine.graph.city_size * 2.0, 1.0), 1.0),
                min(travel_time / max(self.engine.duration, 1.0), 1.0),
                min(task.weight / max(vehicle.max_capacity, 1e-6), 2.0),
                min(task.get_time_remaining(self.engine.current_time) / max(config.MAX_TASK_DEADLINE_BUFFER, 1.0), 1.0),
                dx,
                dy,
            ])
        while len(task_features) < self.top_tasks * self.task_feat_dim:
            task_features.extend([0.0] * self.task_feat_dim)

        # Observation block 4: top candidate charging stations.  Queue length,
        # station type and dynamic price are all preserved here.
        station_features: List[float] = []
        for node_id in self.current_station_candidates:
            station = self.engine.stations[node_id]
            path = self.engine.graph.find_shortest_path(vehicle.current_position, node_id)
            distance = path["distance"] if path else self.engine.graph.city_size * 2.0
            travel_time = path["travel_time"] if path else self.engine.duration
            wait_time = station.get_waiting_time(self.engine.current_time + travel_time)
            dx, dy = self._relative_position(vehicle.current_position, node_id)
            station_info = self.engine.graph.get_station_info(node_id) or {}
            price = station_info.get("current_kwh_price", config.CHARGING_COST_PER_KWH)
            station_features.extend([
                min(distance / max(self.engine.graph.city_size * 2.0, 1.0), 1.0),
                min(travel_time / max(self.engine.duration, 1.0), 1.0),
                min(wait_time / max(self.engine.duration, 1.0), 1.0),
                station.get_load_factor(self.engine.current_time),
                min(price / max(config.CHARGING_COST_PER_KWH * config.PRICE_MULTIPLIER_PEAK, 1e-6), 1.5),
                1.0 if station.type.name == "BSS" else 0.0,
            ])
        while len(station_features) < self.top_stations * self.station_feat_dim:
            station_features.extend([0.0] * self.station_feat_dim)

        obs = np.array(
            global_features + vehicle_features + task_features + station_features + self.current_action_mask.tolist(),
            dtype=np.float32,
        )
        return obs

    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        super().reset(seed=seed)
        if seed is not None:
            self.rng = np.random.default_rng(seed)

        # Each reset creates a new random city instance, which is one of the
        # main reasons the learned policy can transfer to unseen maps.
        self._build_engine(seed=seed)
        self._release_episode_tasks(initial=True)
        self._prepare_decision_round()
        self.last_public_metrics = calculate_total_score(self._public_tasks(), self.engine.vehicles)
        self.last_completed_count = self.last_public_metrics["completed_tasks"]
        self.last_failed_count = self.last_public_metrics["failed_tasks"]
        self.last_completion_rate = self.last_public_metrics["completion_rate"]
        self.stagnation_ticks = 0
        return self._get_obs(), {}

    def _apply_action(self, vehicle: Vehicle, action: int) -> float:
        """
        Immediate action reward.

        This is the short-horizon shaping term.  It teaches the agent basic
        instincts such as:
        - do not idle when a feasible task is available;
        - charge proactively when energy is critical;
        - avoid expensive / congested charging options when possible.
        """

        reward = 0.0
        task_offset = 1
        station_offset = 1 + self.top_tasks

        if action == config.RL_ACTION_WAIT:
            feasible_exists = bool(np.any(self.current_action_mask[1 : 1 + self.top_tasks] > 0.0))
            reward += -0.05 if feasible_exists else 0.02
            return reward

        if task_offset <= action < task_offset + self.top_tasks:
            idx = action - task_offset
            if idx >= len(self.current_task_candidates):
                return -0.30
            task = self.current_task_candidates[idx]
            if self.engine._assign_task(vehicle, task, self.engine.graph, self.engine.current_time):
                urgency = 1.0 - min(task.get_time_remaining(self.engine.current_time) / max(config.MAX_TASK_DEADLINE_BUFFER, 1.0), 1.0)
                weight_ratio = min(task.weight / max(vehicle.max_capacity, 1e-6), 2.0)
                return 0.15 + 0.10 * urgency + 0.05 * weight_ratio
            return -0.20

        if station_offset <= action < station_offset + self.top_stations:
            idx = action - station_offset
            if idx >= len(self.current_station_candidates):
                return -0.25
            node_id = self.current_station_candidates[idx]
            if self.engine._assign_charging(vehicle, node_id, self.engine.stations, self.engine.graph, self.engine.current_time):
                station = self.engine.stations[node_id]
                wait = station.get_waiting_time(self.engine.current_time)
                station_info = self.engine.graph.get_station_info(node_id) or {}
                price = station_info.get("current_kwh_price", config.CHARGING_COST_PER_KWH)
                price_norm = min(
                    price / max(config.CHARGING_COST_PER_KWH * config.PRICE_MULTIPLIER_PEAK, 1e-6),
                    1.5,
                )
                low_battery_bonus = 0.08 if vehicle.current_battery < vehicle.max_battery * 0.35 else -0.03
                return low_battery_bonus - min(wait / max(self.engine.duration, 1.0), 1.0) * 0.05 - 0.04 * price_norm
            return -0.20

        if action == config.RL_ACTION_RETURN:
            if vehicle.current_position == self.engine.graph.depot_id:
                return -0.05
            sent = self.engine._send_to_depot(vehicle, self.engine.current_time)
            if sent:
                low_load = vehicle.current_load < vehicle.max_capacity * 0.25
                return 0.05 if low_load else -0.02
            return -0.10

        return -0.30

    def _advance_world(self) -> Tuple[float, Dict]:
        """
        Advance the simulator after one decision round and compute the shared
        team reward.

        Reward normalization by the episode task budget is important: without
        it, large maps produce much stronger gradients than small maps, and the
        policy underfits the small-scale setting.
        """

        before = calculate_total_score(self._public_tasks(), self.engine.vehicles)
        self.engine._record_stats()
        # 小白说明：
        # duration 是“新任务生成窗口”，不是最终结算点。
        # 如果已经过了生成窗口但还有任务没完成，就进入收尾期：
        # 不再生成新任务，只让车辆继续跑，直到任务完成或超过 3 小时自然失败。
        self.engine._tick_physics(
            release_new_tasks=False,
            allow_overtime=self.engine.current_time >= self.engine.duration,
        )
        after = calculate_total_score(self._public_tasks(), self.engine.vehicles)

        newly_completed = after["completed_tasks"] - self.last_completed_count
        newly_failed = after["failed_tasks"] - self.last_failed_count
        completion_rate_delta = after["completion_rate"] - self.last_completion_rate
        self.last_completed_count = after["completed_tasks"]
        self.last_failed_count = after["failed_tasks"]
        self.last_completion_rate = after["completion_rate"]
        self.last_public_metrics = after

        total_task_budget = max(float(self.total_task_budget), 1.0)
        completion_norm = newly_completed / total_task_budget
        failure_norm = newly_failed / total_task_budget
        pending_ratio = after["pending_tasks"] / total_task_budget

        reward = 0.0

        # Core mission objective: finish more tasks, fail fewer tasks.
        reward += completion_norm * 30.0
        reward -= failure_norm * 36.0

        # Extra shaping terms encourage the model to improve the whole system,
        # not just the raw task count.
        reward += completion_rate_delta / 5.0
        reward += np.clip((before["total_cost"] - after["total_cost"]) / 180.0, -1.0, 1.0)
        reward -= max(0.0, after["delay_penalty"] - before["delay_penalty"]) / max(60.0, total_task_budget * 4.0)
        reward -= max(0.0, after["charging_cost"] - before["charging_cost"]) / max(50.0, total_task_budget * 2.0)
        reward += max(0.0, after["early_bonus"] - before["early_bonus"]) / max(80.0, total_task_budget * 2.0)
        reward -= pending_ratio * 0.6

        if self.engine.stations:
            queue_pressure = float(np.mean([
                station.get_load_factor(self.engine.current_time)
                for station in self.engine.stations.values()
            ]))
            reward -= queue_pressure * 0.08

        cost_improved = after["total_cost"] < before["total_cost"] - 1e-6
        if newly_completed <= 0 and not cost_improved:
            # Long no-progress phases usually mean the fleet is stuck in a bad
            # loop.  Truncating early prevents the agent from spending too much
            # time learning from obviously collapsed trajectories.
            self.stagnation_ticks += 1
        else:
            self.stagnation_ticks = 0

        info = {
            "completion_rate": float(after["completion_rate"]),
            "completed_tasks": int(after["completed_tasks"]),
            "failed_tasks": int(after["failed_tasks"]),
            "pending_tasks": int(after["pending_tasks"]),
            "new_completed": int(max(newly_completed, 0)),
            "new_failed": int(max(newly_failed, 0)),
            "delay_penalty": float(after["delay_penalty"]),
            "charging_cost": float(after["charging_cost"]),
            "stagnation_ticks": int(self.stagnation_ticks),
            "completion_rate_delta": float(completion_rate_delta),
        }
        return float(reward), info

    def _episode_done(self) -> bool:
        """只有生成窗口结束且公开任务全部完成/失败时，MARL 回合才真正结束。"""
        return self.engine.current_time >= self.engine.duration and not self.engine._has_unsettled_public_tasks()

    def step(self, action: int):
        if self.active_vehicle_id is None:
            # No vehicle needs a decision right now, so we simply advance the
            # simulator until the next decision round becomes available.
            reward, info = self._advance_world()
            done = self._episode_done()
            truncated = False if self.engine._has_unsettled_public_tasks() else self.stagnation_ticks >= config.RL_STAGNATION_LIMIT_TICKS
            if not done and self.engine.current_time < self.engine.duration:
                self._release_episode_tasks(initial=False)
                self._prepare_decision_round()
            return self._get_obs(), reward, done, truncated, info

        vehicle = self.engine.vehicles[self.active_vehicle_id]
        reward = self._apply_action(vehicle, int(action))
        self.decisions_in_round += 1
        self._advance_to_next_vehicle()

        info = {
            "completion_rate": float(self.last_public_metrics.get("completion_rate", 0.0)),
            "completed_tasks": int(self.last_public_metrics.get("completed_tasks", 0)),
            "failed_tasks": int(self.last_public_metrics.get("failed_tasks", 0)),
            "pending_tasks": int(self.last_public_metrics.get("pending_tasks", 0)),
        }

        if self.active_vehicle_id is None or self.decisions_in_round >= config.RL_MAX_DECISIONS_PER_TICK:
            # End of the current multi-agent decision round:
            # all selected vehicles have acted once, so we now apply the shared
            # world-transition reward.
            world_reward, world_info = self._advance_world()
            reward += world_reward
            info.update(world_info)

            done = self._episode_done()
            truncated = False if self.engine._has_unsettled_public_tasks() else self.stagnation_ticks >= config.RL_STAGNATION_LIMIT_TICKS
            if not done and self.engine.current_time < self.engine.duration:
                self._release_episode_tasks(initial=False)
                self._prepare_decision_round()
            obs = self._get_obs()
            return obs, float(np.clip(reward, -5.0, 5.0)), done, truncated, info

        obs = self._get_obs()
        return obs, float(np.clip(reward, -5.0, 5.0)), False, False, info

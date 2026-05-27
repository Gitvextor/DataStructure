"""
Specialized multi-agent PPO training for small and medium EV-fleet instances.

This file intentionally keeps the same business constraints as `rl_env3.py`:
- graph-based road network and shortest-path routing;
- dynamic task arrivals with time / weight / location;
- battery, cargo, depot return, congestion, electricity price changes;
- charging-station queueing and load pressure;
- cooperative task splitting for oversized tasks.

The difference is the training strategy and reward shaping:
- training only focuses on small / medium scales;
- every episode uses a shorter focused window to prevent one early mistake
  from poisoning the whole long rollout;
- the start time of day is randomized so the policy still sees road/electricity
  peaks and remains transferable to new maps;
- reward shaping emphasizes urgent-task cleanup, queue control, and reducing
  idle / battery-crisis vehicles in small and medium settings.
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CallbackList
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecMonitor

import config
from evaluation.scoring import calculate_total_score
from models.graph import CityGraph
from models.task import TaskStatus
from models.vehicle import VehicleStatus
from rl_env3 import LogisticsEnv
from train_rl3_v4 import (
    AttentionFleetFeatureExtractor,
    FleetFeatureExtractor,
    SaveEveryNStepsCallback,
    check_device,
    configure_loaded_model,
    has_tensorboard,
    linear_schedule,
    save_final_model,
)


class SmallMediumSpecialistEnv(LogisticsEnv):
    """
    MARL environment specialized for small / medium training.

    We keep the original multi-agent sequential decision interface but modify:
    1. episode slicing: a shorter focused window instead of one long rollout;
    2. day-start randomization: expose peak traffic / electricity patterns;
    3. reward shaping: prioritize urgent-task clearance and charging discipline.
    """

    def __init__(
        self,
        scale: str = "small",
        map_path: str = None,
        map_profile: str = "default",
        focused_episode_minutes: Optional[float] = None,
        day_start_mode: str = "peak_mix",
    ):
        if scale not in ("small", "medium"):
            raise ValueError("SmallMediumSpecialistEnv only supports 'small' or 'medium'.")
        super().__init__(scale=scale, map_path=map_path, map_profile=map_profile)
        self.focused_episode_minutes = (
            float(focused_episode_minutes)
            if focused_episode_minutes is not None and focused_episode_minutes > 0
            else None
        )
        self.day_start_mode = day_start_mode
        self.reference_duration = float(self.s_config["duration"])
        self.episode_start_time = 0.0
        self.episode_end_time = self.reference_duration
        self.window_task_budget = int(self.s_config["num_tasks"])

    def _window_minutes(self) -> float:
        if self.focused_episode_minutes is None:
            defaults = {
                "small": min(180.0, self.reference_duration),
                "medium": min(300.0, self.reference_duration),
            }
            return defaults[self.scale]
        return min(self.focused_episode_minutes, self.reference_duration)

    def _sample_day_start_offset(self, window_minutes: float) -> float:
        max_start = max(0.0, 24.0 * 60.0 - window_minutes)
        if self.day_start_mode == "fixed_zero":
            return 0.0
        if self.day_start_mode == "random":
            max_slot = int(max_start / max(config.TIME_STEP, 1))
            return float(self.rng.integers(0, max_slot + 1)) * float(config.TIME_STEP)

        candidates = [0.0, 360.0, 600.0, 840.0]
        feasible = [value for value in candidates if value <= max_start]
        if not feasible:
            return 0.0
        return float(feasible[int(self.rng.integers(0, len(feasible)))])

    def _focus_metrics(self) -> Dict[str, float]:
        public_tasks = self._public_tasks()
        pending = [task for task in public_tasks if task.status == TaskStatus.PENDING]
        urgent_pending = [
            task for task in pending if task.get_time_remaining(self.engine.current_time) <= 30.0
        ]

        deadline_pressure = 0.0
        if pending:
            deadline_pressure = float(
                np.mean(
                    [
                        max(0.0, 30.0 - task.get_time_remaining(self.engine.current_time)) / 30.0
                        for task in pending
                    ]
                )
            )

        idle_vehicles = [vehicle for vehicle in self.engine.vehicles if vehicle.status == VehicleStatus.IDLE]
        idle_ratio = len(idle_vehicles) / max(len(self.engine.vehicles), 1)
        critical_energy_ratio = len(
            [
                vehicle
                for vehicle in idle_vehicles
                if vehicle.current_battery < vehicle.max_battery * 0.28
                and vehicle.current_position != self.engine.graph.depot_id
            ]
        ) / max(len(self.engine.vehicles), 1)

        queue_pressure = 0.0
        if self.engine.stations:
            queue_pressure = float(
                np.mean(
                    [
                        station.get_load_factor(self.engine.current_time)
                        for station in self.engine.stations.values()
                    ]
                )
            )

        return {
            "urgent_pending": float(len(urgent_pending)),
            "deadline_pressure": deadline_pressure,
            "idle_ratio": idle_ratio,
            "critical_energy_ratio": critical_energy_ratio,
            "queue_pressure": queue_pressure,
        }

    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        super(LogisticsEnv, self).reset(seed=seed)
        if seed is not None:
            self.rng = np.random.default_rng(seed)

        self._build_engine(seed=seed)

        window_minutes = self._window_minutes()
        day_start = self._sample_day_start_offset(window_minutes)
        self.engine.current_time = day_start
        self.engine.duration = day_start + window_minutes
        self.engine.graph.set_current_time(day_start)
        self.episode_start_time = day_start
        self.episode_end_time = self.engine.duration

        density_ratio = window_minutes / max(self.reference_duration, 1.0)
        scaled_budget = int(round(self.s_config["num_tasks"] * density_ratio))
        scaled_budget = max(max(2, self.s_config["num_vehicles"]), scaled_budget)
        self.window_task_budget = scaled_budget
        self.remaining_task_budget = self.window_task_budget
        self.episode_generated_tasks = 0

        self._release_episode_tasks(initial=True)
        self._prepare_decision_round()
        self.last_public_metrics = calculate_total_score(self._public_tasks(), self.engine.vehicles)
        self.last_completed_count = self.last_public_metrics["completed_tasks"]
        self.last_failed_count = self.last_public_metrics["failed_tasks"]
        self.last_completion_rate = self.last_public_metrics["completion_rate"]
        self.stagnation_ticks = 0
        return self._get_obs(), {}

    def _apply_action(self, vehicle, action: int) -> float:
        reward = 0.0
        task_offset = 1
        station_offset = 1 + self.top_tasks

        if action == config.RL_ACTION_WAIT:
            feasible_task_count = int(np.sum(self.current_action_mask[1 : 1 + self.top_tasks] > 0.0))
            urgent_visible = sum(
                1
                for task in self.current_task_candidates
                if task.get_time_remaining(self.engine.current_time) <= 30.0
            )
            if feasible_task_count > 0:
                reward -= 0.08 + 0.03 * min(urgent_visible, 2)
            else:
                low_battery = vehicle.current_battery < vehicle.max_battery * 0.25
                reward += 0.01 if low_battery else 0.03
            return reward

        if task_offset <= action < task_offset + self.top_tasks:
            idx = action - task_offset
            if idx >= len(self.current_task_candidates):
                return -0.35
            task = self.current_task_candidates[idx]
            if self.engine._assign_task(vehicle, task, self.engine.graph, self.engine.current_time):
                path = self.engine.graph.find_shortest_path(vehicle.current_position, task.location_node)
                travel_time = path["travel_time"] if path else self.engine.duration
                urgency = 1.0 - min(
                    task.get_time_remaining(self.engine.current_time) / max(config.MAX_TASK_DEADLINE_BUFFER, 1.0),
                    1.0,
                )
                slack_after_dispatch = task.get_time_remaining(self.engine.current_time) - travel_time
                slack_bonus = 0.10 if slack_after_dispatch <= 20.0 else 0.03
                distance_norm = min(path["distance"] / max(self.engine.graph.city_size * 2.0, 1.0), 1.0) if path else 1.0
                weight_ratio = min(task.weight / max(vehicle.max_capacity, 1e-6), 1.5)
                return 0.22 + 0.14 * urgency + 0.08 * weight_ratio + slack_bonus - 0.06 * distance_norm
            return -0.24

        if station_offset <= action < station_offset + self.top_stations:
            idx = action - station_offset
            if idx >= len(self.current_station_candidates):
                return -0.28
            node_id = self.current_station_candidates[idx]
            if self.engine._assign_charging(vehicle, node_id, self.engine.stations, self.engine.graph, self.engine.current_time):
                station = self.engine.stations[node_id]
                wait_time = station.get_waiting_time(self.engine.current_time)
                load_factor = station.get_load_factor(self.engine.current_time)
                station_info = self.engine.graph.get_station_info(node_id) or {}
                price = station_info.get("current_kwh_price", config.CHARGING_COST_PER_KWH)
                price_norm = min(
                    price / max(config.CHARGING_COST_PER_KWH * config.PRICE_MULTIPLIER_PEAK, 1e-6),
                    1.5,
                )
                low_battery_bonus = 0.14 if vehicle.current_battery < vehicle.max_battery * 0.32 else -0.04
                return low_battery_bonus - 0.06 * min(wait_time / max(self._window_minutes(), 1.0), 1.0) - 0.06 * load_factor - 0.04 * price_norm
            return -0.22

        if action == config.RL_ACTION_RETURN:
            if vehicle.current_position == self.engine.graph.depot_id:
                return -0.06
            feasible_tasks = bool(np.any(self.current_action_mask[1 : 1 + self.top_tasks] > 0.0))
            should_return = vehicle.current_load < vehicle.max_capacity * 0.22 or not feasible_tasks
            if self.engine._send_to_depot(vehicle, self.engine.current_time):
                return 0.09 if should_return else -0.04
            return -0.12

        return -0.35

    def _advance_world(self) -> Tuple[float, Dict]:
        before = calculate_total_score(self._public_tasks(), self.engine.vehicles)
        before_focus = self._focus_metrics()

        self.engine._record_stats()
        self.engine._tick_physics(release_new_tasks=False)

        after = calculate_total_score(self._public_tasks(), self.engine.vehicles)
        after_focus = self._focus_metrics()

        newly_completed = after["completed_tasks"] - self.last_completed_count
        newly_failed = after["failed_tasks"] - self.last_failed_count
        completion_rate_delta = after["completion_rate"] - self.last_completion_rate
        self.last_completed_count = after["completed_tasks"]
        self.last_failed_count = after["failed_tasks"]
        self.last_completion_rate = after["completion_rate"]
        self.last_public_metrics = after

        total_task_budget = max(float(self.window_task_budget), 1.0)
        completion_norm = newly_completed / total_task_budget
        failure_norm = newly_failed / total_task_budget
        pending_ratio = after["pending_tasks"] / total_task_budget
        urgent_relief = (before_focus["urgent_pending"] - after_focus["urgent_pending"]) / max(total_task_budget, 1.0)
        pressure_relief = before_focus["deadline_pressure"] - after_focus["deadline_pressure"]
        queue_relief = before_focus["queue_pressure"] - after_focus["queue_pressure"]

        reward = 0.0
        reward += completion_norm * 34.0
        reward -= failure_norm * 40.0
        reward += completion_rate_delta / 4.0
        reward += np.clip((before["total_cost"] - after["total_cost"]) / 150.0, -1.2, 1.2)
        reward -= max(0.0, after["delay_penalty"] - before["delay_penalty"]) / max(40.0, total_task_budget * 3.0)
        reward -= max(0.0, after["charging_cost"] - before["charging_cost"]) / max(35.0, total_task_budget * 1.5)
        reward += max(0.0, after["early_bonus"] - before["early_bonus"]) / max(60.0, total_task_budget * 1.5)

        reward += urgent_relief * 8.0
        reward += pressure_relief * 2.5
        reward -= pending_ratio * 0.70
        if after["pending_tasks"] > 0:
            reward -= after_focus["idle_ratio"] * 0.55
        reward -= after_focus["critical_energy_ratio"] * 0.45
        reward -= after_focus["queue_pressure"] * 0.12
        reward += np.clip(queue_relief, -1.0, 1.0) * 0.10

        progress = (
            newly_completed > 0
            or urgent_relief > 0
            or pressure_relief > 1e-6
            or after["total_cost"] < before["total_cost"] - 1e-6
        )
        if progress:
            self.stagnation_ticks = 0
        else:
            self.stagnation_ticks += 1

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
            "urgent_pending": float(after_focus["urgent_pending"]),
            "deadline_pressure": float(after_focus["deadline_pressure"]),
            "idle_ratio": float(after_focus["idle_ratio"]),
            "queue_pressure": float(after_focus["queue_pressure"]),
            "critical_energy_ratio": float(after_focus["critical_energy_ratio"]),
        }
        return float(reward), info

    def _is_done(self) -> bool:
        return self.engine.current_time >= self.episode_end_time - 1e-6

    def step(self, action: int):
        if self.active_vehicle_id is None:
            reward, info = self._advance_world()
            done = self._is_done()
            truncated = self.stagnation_ticks >= config.RL_STAGNATION_LIMIT_TICKS
            if not done:
                self._release_episode_tasks(initial=False)
                self._prepare_decision_round()
            return self._get_obs(), float(np.clip(reward, -5.0, 5.0)), done, truncated, info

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
            world_reward, world_info = self._advance_world()
            reward += world_reward
            info.update(world_info)

            done = self._is_done()
            truncated = self.stagnation_ticks >= config.RL_STAGNATION_LIMIT_TICKS
            if not done:
                self._release_episode_tasks(initial=False)
                self._prepare_decision_round()
            obs = self._get_obs()
            return obs, float(np.clip(reward, -5.0, 5.0)), done, truncated, info

        obs = self._get_obs()
        return obs, float(np.clip(reward, -5.0, 5.0)), False, False, info


class FocusedMetricsCallback(BaseCallback):
    """Print training diagnostics that matter for small / medium dispatch."""

    def __init__(self, check_freq: int = 2000, verbose: int = 0):
        super().__init__(verbose)
        self.check_freq = check_freq

    def _on_step(self) -> bool:
        if self.num_timesteps % self.check_freq != 0:
            return True

        infos = self.locals.get("infos", [])
        if not infos:
            return True

        def collect(key: str) -> List[float]:
            return [float(info[key]) for info in infos if key in info]

        completion = collect("completion_rate")
        urgent_pending = collect("urgent_pending")
        queue_pressure = collect("queue_pressure")
        idle_ratio = collect("idle_ratio")
        print("\n" + "=" * 60)
        print(f"[Small/Medium MARL] timesteps={self.num_timesteps}")
        if completion:
            print(f"completion_rate_mean={np.mean(completion):.2f}%")
        if urgent_pending:
            print(f"urgent_pending_mean={np.mean(urgent_pending):.2f}")
        if queue_pressure:
            print(f"queue_pressure_mean={np.mean(queue_pressure):.3f}")
        if idle_ratio:
            print(f"idle_ratio_mean={np.mean(idle_ratio):.3f}")
        print("=" * 60 + "\n")
        return True


def make_env(
    scale: str,
    base_seed: int,
    rank: int,
    map_profile: str = "default",
    map_path: str = "",
    focused_episode_minutes: Optional[float] = None,
    day_start_mode: str = "peak_mix",
):
    def _init():
        env = SmallMediumSpecialistEnv(
            scale=scale,
            map_profile=map_profile,
            map_path=map_path or None,
            focused_episode_minutes=focused_episode_minutes,
            day_start_mode=day_start_mode,
        )
        env.reset(seed=base_seed + rank * 9973)
        return env

    return _init


def resolve_scale_mix(mix: str, num_envs: int) -> List[str]:
    presets = {
        "small_only": ["small", "small", "small", "small"],
        "balanced_sm": ["small", "medium", "small", "medium"],
        "curriculum_sm": ["small", "small", "small", "medium"],
        "medium_recovery": ["small", "medium", "medium", "medium"],
    }
    scales = list(presets.get(mix, presets["balanced_sm"]))
    while len(scales) < num_envs:
        scales.extend(presets.get(mix, presets["balanced_sm"]))
    return scales[:num_envs]


def resolve_map_profile_mix(mix: str, num_envs: int) -> List[str]:
    presets = {
        "default": ["default"],
        "robust": ["default", "wide_sparse", "dense_core", "long_corridor"],
        "unseen_focus": ["wide_sparse", "dense_core", "default", "long_corridor"],
    }
    profiles = list(presets.get(mix, presets["default"]))
    while len(profiles) < num_envs:
        profiles.extend(presets.get(mix, presets["default"]))
    return profiles[:num_envs]


def build_env(
    num_envs: int,
    base_seed: int,
    scale_mix: str,
    map_profile_mix: str,
    focused_episode_minutes: Optional[float],
    day_start_mode: str,
):
    scales = resolve_scale_mix(scale_mix, num_envs)
    profiles = resolve_map_profile_mix(map_profile_mix, num_envs)
    env_fns = [
        make_env(
            scale=scales[idx],
            base_seed=base_seed,
            rank=idx,
            map_profile=profiles[idx],
            focused_episode_minutes=focused_episode_minutes,
            day_start_mode=day_start_mode,
        )
        for idx in range(num_envs)
    ]
    try:
        vec_env = SubprocVecEnv(env_fns, start_method="spawn")
        print(f"Using SubprocVecEnv for small/medium training. scales={scales}, map_profiles={profiles}")
    except Exception as exc:
        print(
            f"SubprocVecEnv unavailable ({type(exc).__name__}: {exc}). "
            f"Falling back to DummyVecEnv. scales={scales}, map_profiles={profiles}"
        )
        vec_env = DummyVecEnv(env_fns)
    return VecMonitor(vec_env)


def evaluate_model(
    model: PPO,
    scale: str,
    episodes: int,
    map_profile: str = "default",
    map_path: str = None,
    focused_episode_minutes: Optional[float] = None,
    day_start_mode: str = "peak_mix",
) -> Dict[str, float]:
    rewards: List[float] = []
    completion_rates: List[float] = []
    completed_tasks: List[int] = []
    failed_tasks: List[int] = []

    for seed_offset in range(episodes):
        env = SmallMediumSpecialistEnv(
            scale=scale,
            map_profile=map_profile,
            map_path=map_path,
            focused_episode_minutes=focused_episode_minutes,
            day_start_mode=day_start_mode,
        )
        obs, _ = env.reset(seed=config.RANDOM_SEED + 70_000 + seed_offset * 37)
        done = False
        truncated = False
        episode_reward = 0.0
        info: Dict = {}
        while not (done or truncated):
            action, _ = model.predict(obs, deterministic=True)
            obs, reward, done, truncated, info = env.step(action)
            episode_reward += reward
        rewards.append(episode_reward)
        completion_rates.append(info.get("completion_rate", 0.0))
        completed_tasks.append(info.get("completed_tasks", 0))
        failed_tasks.append(info.get("failed_tasks", 0))

    return {
        "reward_mean": float(np.mean(rewards)),
        "reward_std": float(np.std(rewards)),
        "completion_rate_mean": float(np.mean(completion_rates)),
        "completed_tasks_mean": float(np.mean(completed_tasks)),
        "failed_tasks_mean": float(np.mean(failed_tasks)),
    }


def create_named_test_map(scale: str, output_dir: str = "models", seed: Optional[int] = None) -> str:
    if scale not in ("small", "medium"):
        raise ValueError("Named test maps are only defined for 'small' and 'medium'.")

    presets = {
        "small": {
            "city_size": 44.0,
            "num_road_nodes": 20,
            "graph_neighbor_k": 3,
            "one_way_street_count": 4,
            "seed_shift": 101,
        },
        "medium": {
            "city_size": 68.0,
            "num_road_nodes": 34,
            "graph_neighbor_k": 5,
            "one_way_street_count": 6,
            "seed_shift": 202,
        },
    }
    preset = presets[scale]
    map_seed = int(seed if seed is not None else config.RANDOM_SEED + preset["seed_shift"])
    filename = f"newmap_{scale}_testmap.json"
    target = Path(output_dir) / filename
    graph = CityGraph(
        city_size=preset["city_size"],
        random_seed=map_seed,
        num_road_nodes=preset["num_road_nodes"],
        graph_neighbor_k=preset["graph_neighbor_k"],
        one_way_street_count=preset["one_way_street_count"],
    )
    graph.add_charging_stations(config.SCALES[scale]["num_stations"])
    graph.save_to_json(str(target))
    print(f"named_test_map_saved={target.resolve()}")
    return str(target.resolve())


def prepare_named_test_maps(test_map_scale: str, output_dir: str, seed: int) -> Dict[str, str]:
    scales = ["small", "medium"] if test_map_scale == "both" else [test_map_scale]
    result = {}
    for index, scale in enumerate(scales):
        result[scale] = create_named_test_map(scale, output_dir=output_dir, seed=seed + index * 17)
    return result


def evaluate_named_test_maps(
    model: PPO,
    episodes: int,
    test_map_scale: str,
    output_dir: str,
    seed: int,
) -> Dict[str, Dict[str, float]]:
    maps = prepare_named_test_maps(test_map_scale=test_map_scale, output_dir=output_dir, seed=seed)
    result = {}
    for scale, map_path in maps.items():
        result[f"{scale}:{Path(map_path).name}"] = evaluate_model(
            model=model,
            scale=scale,
            episodes=episodes,
            map_path=map_path,
            focused_episode_minutes=float(config.SCALES[scale]["duration"]),
            day_start_mode="peak_mix",
        )
    return result


def print_evaluation(title: str, summary: Dict[str, Dict[str, float]]):
    print("\n" + "=" * 60)
    print(title)
    for key, metrics in summary.items():
        print(
            f"{key}: reward_mean={metrics['reward_mean']:.2f}, "
            f"reward_std={metrics['reward_std']:.2f}, "
            f"completion_rate_mean={metrics['completion_rate_mean']:.2f}%, "
            f"completed_tasks_mean={metrics['completed_tasks_mean']:.2f}, "
            f"failed_tasks_mean={metrics['failed_tasks_mean']:.2f}"
        )
    print("=" * 60 + "\n")


def parse_args():
    parser = argparse.ArgumentParser(description="Train the small/medium specialized multi-agent PPO scheduler.")
    parser.add_argument("--timesteps", type=int, default=300000, help="Total training timesteps.")
    parser.add_argument("--num-envs", type=int, default=4, help="Number of vectorized environments.")
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED, help="Base random seed.")
    parser.add_argument(
        "--save-path",
        type=str,
        default=os.path.join("models", "rl_marl_small_medium_specialist"),
        help="Path prefix for the saved final model.",
    )
    parser.add_argument(
        "--resume",
        type=str,
        default="",
        help="Optional existing PPO zip file to continue training from.",
    )
    parser.add_argument(
        "--scale-mix",
        type=str,
        default="balanced_sm",
        choices=["small_only", "balanced_sm", "curriculum_sm", "medium_recovery"],
        help="Training scale mixture specialized for small and medium instances.",
    )
    parser.add_argument(
        "--map-profile-mix",
        type=str,
        default="robust",
        choices=["default", "robust", "unseen_focus"],
        help="Map-profile mixture used during training.",
    )
    parser.add_argument(
        "--feature-extractor",
        type=str,
        default="attention",
        choices=["fleet", "attention"],
        help="Feature extractor for new training runs.",
    )
    parser.add_argument(
        "--learning-rate",
        type=float,
        default=2.5e-4,
        help="Initial learning rate used by the linear decay schedule.",
    )
    parser.add_argument(
        "--lr-final-ratio",
        type=float,
        default=0.12,
        help="Final learning-rate ratio kept at the end of the schedule.",
    )
    parser.add_argument(
        "--focused-episode-minutes",
        type=float,
        default=0.0,
        help="Optional shorter simulated episode window. 0 means the built-in short window for this scale.",
    )
    parser.add_argument(
        "--day-start-mode",
        type=str,
        default="peak_mix",
        choices=["fixed_zero", "random", "peak_mix"],
        help="How to randomize the simulated time-of-day of each episode.",
    )
    parser.add_argument(
        "--checkpoint-freq",
        type=int,
        default=50000,
        help="How often to save intermediate checkpoints.",
    )
    parser.add_argument(
        "--checkpoint-prefix",
        type=str,
        default=os.path.join("models", "marl_small_medium_checkpoint"),
        help="Path prefix used by periodic checkpoints.",
    )
    parser.add_argument(
        "--eval-episodes",
        type=int,
        default=4,
        help="Episodes per scale used in the final quick evaluation.",
    )
    parser.add_argument(
        "--prepare-test-maps",
        action="store_true",
        help="Generate named transfer-test maps like newmap_small_testmap.json.",
    )
    parser.add_argument(
        "--evaluate-named-testmaps",
        action="store_true",
        help="Evaluate the trained model on the named new-map files.",
    )
    parser.add_argument(
        "--test-map-scale",
        type=str,
        default="both",
        choices=["small", "medium", "both"],
        help="Which named test maps to generate/evaluate.",
    )
    parser.add_argument(
        "--test-map-dir",
        type=str,
        default="models",
        help="Directory where named test maps are stored.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    device = check_device()

    if args.prepare_test_maps:
        prepare_named_test_maps(args.test_map_scale, args.test_map_dir, args.seed)

    focused_episode_minutes = args.focused_episode_minutes if args.focused_episode_minutes > 0 else None
    env = build_env(
        num_envs=args.num_envs,
        base_seed=args.seed,
        scale_mix=args.scale_mix,
        map_profile_mix=args.map_profile_mix,
        focused_episode_minutes=focused_episode_minutes,
        day_start_mode=args.day_start_mode,
    )

    tensorboard_log = "logs_v4" if has_tensorboard() else None
    if tensorboard_log is None:
        print("tensorboard not found, training will continue without TensorBoard logging.")

    extractor_class = AttentionFleetFeatureExtractor if args.feature_extractor == "attention" else FleetFeatureExtractor
    policy_kwargs = dict(
        features_extractor_class=extractor_class,
        features_extractor_kwargs=dict(features_dim=256),
        net_arch=dict(pi=[256, 256, 128], vf=[256, 256, 128]),
    )

    if args.resume:
        print(f"Resuming from {args.resume}")
        model = PPO.load(args.resume, env=env, device=device)
        configure_loaded_model(
            model,
            learning_rate=args.learning_rate,
            lr_final_ratio=args.lr_final_ratio,
        )
    else:
        model = PPO(
            "MlpPolicy",
            env,
            device=device,
            learning_rate=linear_schedule(args.learning_rate, final_ratio=args.lr_final_ratio),
            n_steps=512,
            batch_size=512,
            n_epochs=10,
            gamma=0.995,
            gae_lambda=0.97,
            ent_coef=0.012,
            vf_coef=0.65,
            clip_range=0.18,
            normalize_advantage=True,
            tensorboard_log=tensorboard_log,
            policy_kwargs=policy_kwargs,
            verbose=1,
            seed=args.seed,
        )

    callbacks = CallbackList(
        [
            FocusedMetricsCallback(check_freq=2000),
            SaveEveryNStepsCallback(save_freq=args.checkpoint_freq, save_path=args.checkpoint_prefix),
        ]
    )

    start_time = time.time()
    model.learn(
        total_timesteps=args.timesteps,
        callback=callbacks,
        reset_num_timesteps=not bool(args.resume),
    )
    elapsed = time.time() - start_time
    print(f"training_finished_seconds={elapsed:.2f}")

    save_final_model(model, args.save_path)

    standard_summary = {
        scale: evaluate_model(
            model=model,
            scale=scale,
            episodes=args.eval_episodes,
            focused_episode_minutes=float(config.SCALES[scale]["duration"]),
            day_start_mode="peak_mix",
        )
        for scale in ("small", "medium")
    }
    print_evaluation("Small/Medium Evaluation", standard_summary)

    if args.evaluate_named_testmaps:
        named_summary = evaluate_named_test_maps(
            model=model,
            episodes=args.eval_episodes,
            test_map_scale=args.test_map_scale,
            output_dir=args.test_map_dir,
            seed=args.seed,
        )
        print_evaluation("Named New-Map Transfer Evaluation", named_summary)


if __name__ == "__main__":
    main()

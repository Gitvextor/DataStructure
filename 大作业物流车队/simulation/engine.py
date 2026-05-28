"""
Main simulation engine for the EV fleet scheduling project.

The public class name and most public method names are preserved so the rest of
the project can keep calling the engine in the old way, while the internal
logic is rebuilt around a cleaner state machine.
"""

from __future__ import annotations

import copy
from typing import Dict, List, Optional, Tuple

import numpy as np

import config
from evaluation.scoring import calculate_total_score
from meta_hyper_bridge import dispatch_hyper_heuristic, dispatch_meta_heuristic
from models.graph import CityGraph
from models.station import ChargingStation, StationType
from models.task import Task, TaskStatus
from models.vehicle import Vehicle, VehicleStatus
from simulation.cooperative_scheduler import generate_cooperative_assignments
from simulation.generator import TaskGenerator


class SimulationEngine:
    """Dynamic EV fleet scheduling simulator."""

    def __init__(
        self,
        num_vehicles: int = 5,
        num_stations: int = 10,
        duration: float = None,
        random_seed: int = None,
        task_generation_rate: float = None,
        graph: CityGraph = None,
        map_path: str = None,
        map_profile: str = "default",
        scenario_path: str = None,
    ):
        self.random_seed = random_seed if random_seed is not None else config.RANDOM_SEED
        self.rng = np.random.default_rng(self.random_seed)
        self.time_step = float(getattr(config, "TIME_STEP", 5.0))
        self.duration = float(duration if duration is not None else config.SIMULATION_DURATION)
        self.num_vehicles = int(num_vehicles)
        self.num_stations = int(num_stations)
        self.scenario_path = scenario_path
        self.scenario_payload = None
        self.scenario_tasks = []
        self._next_scenario_task_index = 0
        max_battery = config.DEFAULT_MAX_BATTERY
        max_capacity = config.DEFAULT_MAX_CAPACITY
        consumption_rate = config.DEFAULT_CONSUMPTION_RATE

        if scenario_path:
            from integration_common import resolve_runtime_path
            from scenario_manager import load_scenario

            self.scenario_payload = load_scenario(scenario_path)
            self.scenario_tasks = sorted(
                self.scenario_payload.get("tasks", []),
                key=lambda item: (float(item.get("generation_time", 0.0)), int(item.get("task_id", 0))),
            )
            map_path = resolve_runtime_path(self.scenario_payload.get("map_path", map_path))
            self.duration = float(self.scenario_payload.get("duration", self.duration))
            self.num_vehicles = int(self.scenario_payload.get("num_vehicles", self.num_vehicles))
            max_battery = float(self.scenario_payload.get("max_battery", max_battery))
            max_capacity = float(self.scenario_payload.get("max_capacity", max_capacity))
            consumption_rate = float(self.scenario_payload.get("consumption_rate", consumption_rate))
        self.task_generation_rate = (
            float(task_generation_rate)
            if task_generation_rate is not None
            else float(config.TASK_GENERATION_RATE)
        )

        if graph is not None:
            self.graph = copy.deepcopy(graph)
        elif map_path:
            self.graph = CityGraph.load_from_json(map_path)
        else:
            profile = dict(getattr(config, "MAP_PROFILES", {}).get(map_profile, config.MAP_PROFILES["default"]))
            self.graph = CityGraph(
                city_size=profile.get("city_size", config.CITY_SIZE),
                random_seed=self.random_seed,
                num_road_nodes=profile.get("num_road_nodes", config.NUM_ROAD_NODES),
                graph_neighbor_k=profile.get("graph_neighbor_k", config.GRAPH_NEIGHBOR_K),
                one_way_street_count=profile.get("one_way_street_count", config.ONE_WAY_STREET_COUNT),
            )

        if self.graph.station_ids:
            station_nodes = list(self.graph.station_ids)
            self.num_stations = len(station_nodes)
        else:
            station_nodes = self.graph.add_charging_stations(self.num_stations)
        self.stations: Dict[int, ChargingStation] = {}
        for idx, node_id in enumerate(station_nodes):
            station_info = self.graph.station_details.get(node_id, {"type": "RS"})
            station_type = StationType.BSS if station_info["type"] == "BSS" else StationType.RS
            self.stations[node_id] = ChargingStation(
                station_id=idx,
                node_id=node_id,
                station_type=station_type,
                charging_rate=station_info.get("charging_rate", config.DEFAULT_CHARGING_RATE),
                num_slots=station_info.get("num_slots", config.DEFAULT_NUM_SLOTS),
            )

        self.vehicles: List[Vehicle] = []
        for idx in range(self.num_vehicles):
            vehicle = Vehicle(
                vehicle_id=idx,
                max_battery=max_battery,
                max_capacity=max_capacity,
                consumption_rate=consumption_rate,
                speed=config.DEFAULT_SPEED,
            )
            vehicle.engine = self
            self.vehicles.append(vehicle)

        self.task_generator = TaskGenerator(
            graph=self.graph,
            generation_rate=self.task_generation_rate,
            random_seed=self.random_seed,
        )

        self.current_time = 0.0
        self.all_tasks: List[Task] = []
        self.tasks_by_id: Dict = {}
        self.completed_tasks: List[Task] = []
        self.failed_tasks: List[Task] = []
        self.completed_task_ids = set()
        self.failed_task_ids = set()

        self.history = {}
        self.hyper_state = None
        self._reset()

    def _reset(self):
        for node_id in list(self.graph.task_node_ids):
            self.graph.remove_task_node(node_id)
        self.graph.task_node_ids = []
        self.graph.set_current_time(0.0)

        self.current_time = 0.0
        self.all_tasks = []
        self.tasks_by_id = {}
        self.completed_tasks = []
        self.failed_tasks = []
        self.completed_task_ids = set()
        self.failed_task_ids = set()
        self._next_scenario_task_index = 0
        self.hyper_state = None

        for vehicle in self.vehicles:
            vehicle.reset_for_new_simulation()
            vehicle.engine = self

        for station in self.stations.values():
            station.reset()

        self.task_generator.reset()
        self.history = {
            "time": [],
            "pending_tasks": [],
            "completed_tasks": [],
            "failed_tasks": [],
            "avg_battery": [],
            "vehicles_charging": [],
            "vehicles_snapshot": [],
            "active_tasks_list": [],
        }

    @property
    def pending_tasks(self) -> List[Task]:
        return [task for task in self.all_tasks if task.status == TaskStatus.PENDING and task.parent_id is None]

    def _register_task(self, task: Task):
        self.all_tasks.append(task)
        self.tasks_by_id[task.id] = task

    def _release_new_tasks(self, num_tasks: Optional[int] = None):
        if self.scenario_payload:
            released = 0
            epsilon = 1e-9
            while self._next_scenario_task_index < len(self.scenario_tasks):
                spec = self.scenario_tasks[self._next_scenario_task_index]
                generation_time = float(spec.get("generation_time", 0.0))
                if generation_time > self.current_time + epsilon:
                    break

                coords = spec.get("location_coords") or [spec.get("x", 0.0), spec.get("y", 0.0)]
                x, y = float(coords[0]), float(coords[1])
                location_node = self.graph.add_task_location(x, y, current_time=generation_time)
                task = Task(
                    task_id=spec.get("task_id", self._next_scenario_task_index + 1),
                    generation_time=generation_time,
                    location_node=location_node,
                    weight=float(spec.get("weight", 0.0)),
                    deadline=float(spec.get("deadline", generation_time + config.TASK_DEADLINE_BUFFER)),
                    x=x,
                    y=y,
                )
                self._register_task(task)
                self._next_scenario_task_index += 1
                released += 1
                if num_tasks is not None and released >= int(num_tasks):
                    break
            return

        tasks = self.task_generator.generate_tasks(
            current_time=self.current_time,
            time_step=self.time_step,
            num_tasks=num_tasks,
        )
        for task in tasks:
            self._register_task(task)

    def bootstrap_tasks(self, num_tasks: int):
        self._release_new_tasks(num_tasks=num_tasks)

    def _record_stats(self):
        public_tasks = [task for task in self.all_tasks if task.parent_id is None]
        pending = len([task for task in public_tasks if task.status == TaskStatus.PENDING])
        completed = len([task for task in public_tasks if task.status == TaskStatus.COMPLETED])
        failed = len([task for task in public_tasks if task.status == TaskStatus.FAILED])
        avg_battery = float(np.mean([vehicle.current_battery for vehicle in self.vehicles])) if self.vehicles else 0.0
        charging = len([vehicle for vehicle in self.vehicles if vehicle.status == VehicleStatus.CHARGING])

        self.history["time"].append(self.current_time)
        self.history["pending_tasks"].append(pending)
        self.history["completed_tasks"].append(completed)
        self.history["failed_tasks"].append(failed)
        self.history["avg_battery"].append(avg_battery)
        self.history["vehicles_charging"].append(charging)
        self.history["vehicles_snapshot"].append(self._build_vehicle_snapshot())
        self.history["active_tasks_list"].append(self._build_active_task_list())

    def _get_vehicle_display_position(self, vehicle: Vehicle) -> Tuple[float, float]:
        if vehicle.status == VehicleStatus.IDLE or vehicle.target_node is None or vehicle.remaining_distance <= 0.0:
            return self.graph.get_node_position(vehicle.current_position)

        start_node = vehicle.travel_origin if vehicle.travel_origin is not None else vehicle.current_position
        end_node = vehicle.target_node
        path_info = self.graph.find_shortest_path(start_node, end_node)
        if path_info and len(path_info["path"]) > 1:
            total_dist = max(path_info["distance"], 1e-6)
            dist_covered = max(0.0, min(total_dist, total_dist - vehicle.remaining_distance))
            traversed = 0.0
            path_nodes = path_info["path"]

            for idx in range(len(path_nodes) - 1):
                u = path_nodes[idx]
                v = path_nodes[idx + 1]
                seg_dist = self.graph.get_distance(u, v)
                if traversed + seg_dist >= dist_covered:
                    ratio = 0.0 if seg_dist <= 1e-6 else (dist_covered - traversed) / seg_dist
                    pos_u = self.graph.get_node_position(u)
                    pos_v = self.graph.get_node_position(v)
                    return (
                        pos_u[0] + (pos_v[0] - pos_u[0]) * ratio,
                        pos_u[1] + (pos_v[1] - pos_u[1]) * ratio,
                    )
                traversed += seg_dist

        start_pos = self.graph.get_node_position(start_node)
        end_pos = self.graph.get_node_position(end_node)
        return (
            (start_pos[0] + end_pos[0]) / 2.0,
            (start_pos[1] + end_pos[1]) / 2.0,
        )

    def _build_vehicle_snapshot(self) -> Dict[str, Dict]:
        snapshot = {}
        for vehicle in self.vehicles:
            x, y = self._get_vehicle_display_position(vehicle)
            snapshot[str(vehicle.id)] = {
                "x": float(x),
                "y": float(y),
                "battery": float(vehicle.get_battery_percentage()),
                "load": float(vehicle.current_load),
                "status": vehicle.status.value,
                "task": "无" if vehicle.current_task is None else str(vehicle.current_task.id),
            }
        return snapshot

    def _build_active_task_list(self) -> List[Tuple[str, str]]:
        active_rows = []
        for task in self.all_tasks:
            if task.parent_id is not None:
                continue
            if task.status in (TaskStatus.PENDING, TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS):
                active_rows.append((str(task.id), task.status.value))
        return active_rows

    def _progress_vehicle(self, vehicle: Vehicle, delta_time: float, end_time: float):
        if vehicle.status not in (
            VehicleStatus.EN_ROUTE_TO_TASK,
            VehicleStatus.EN_ROUTE_TO_STATION,
            VehicleStatus.RETURNING,
        ):
            return

        remaining_before = max(vehicle.remaining_time, 0.0)
        if remaining_before <= 0.0:
            self._finalize_vehicle_arrival(vehicle, end_time)
            return

        move_time = min(delta_time, remaining_before)
        move_ratio = move_time / remaining_before
        distance = vehicle.remaining_distance * move_ratio
        vehicle.consume_battery(distance)
        vehicle.remaining_distance = max(0.0, vehicle.remaining_distance - distance)
        vehicle.remaining_time = max(0.0, vehicle.remaining_time - move_time)

        if vehicle.remaining_time <= 1e-6:
            self._finalize_vehicle_arrival(vehicle, end_time)

    def _finalize_vehicle_arrival(self, vehicle: Vehicle, arrival_time: float):
        if vehicle.target_node is not None:
            vehicle.current_position = vehicle.target_node
            if not vehicle.route_history or vehicle.route_history[-1] != vehicle.current_position:
                vehicle.route_history.append(vehicle.current_position)

        if vehicle.status == VehicleStatus.EN_ROUTE_TO_TASK and vehicle.current_task is not None:
            task = vehicle.current_task
            task.start()
            task.complete(arrival_time)
            vehicle.current_task = None
            vehicle.status = VehicleStatus.IDLE
            vehicle.target_node = None
            vehicle.completed_tasks += 1

            if task.parent_id is not None:
                parent = self.tasks_by_id.get(task.parent_id)
                if parent is not None:
                    parent.mark_shadow_completed(task.id, arrival_time)
                    if parent.is_completed() and parent.id not in self.completed_task_ids:
                        self.completed_task_ids.add(parent.id)
                        self.completed_tasks.append(parent)
            elif task.id not in self.completed_task_ids:
                self.completed_task_ids.add(task.id)
                self.completed_tasks.append(task)

        elif vehicle.status == VehicleStatus.EN_ROUTE_TO_STATION:
            self._begin_station_service(vehicle, arrival_time)

        elif vehicle.status == VehicleStatus.RETURNING:
            vehicle.refill_cargo()
            vehicle.status = VehicleStatus.IDLE
            vehicle.target_node = None
            vehicle.current_task = None

    def _begin_station_service(self, vehicle: Vehicle, current_time: float):
        station = self.stations.get(vehicle.current_position)
        if station is None:
            vehicle.status = VehicleStatus.IDLE
            vehicle.target_node = None
            return

        charge_amount = max(0.0, vehicle.max_battery - vehicle.current_battery)
        station.add_vehicle(vehicle, charge_amount, current_time)
        vehicle.status = VehicleStatus.CHARGING
        vehicle.current_station_id = station.node_id
        vehicle.current_charge_cost = station.get_service_cost(charge_amount, current_time)
        vehicle.target_node = None
        vehicle.remaining_distance = 0.0
        vehicle.remaining_time = 0.0

    def _release_vehicle_from_task(self, task: Task):
        for vehicle in self.vehicles:
            if vehicle.current_task is task:
                vehicle.current_task = None
                vehicle.status = VehicleStatus.IDLE
                vehicle.target_node = None
                vehicle.remaining_distance = 0.0
                vehicle.remaining_time = 0.0

    def _mark_task_failed(self, task: Task, current_time: float):
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            return
        task.fail(current_time)
        self._release_vehicle_from_task(task)

        public_task = task
        if task.parent_id is not None:
            parent = self.tasks_by_id.get(task.parent_id)
            if parent is not None and parent.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED):
                parent.fail(current_time)
                public_task = parent

        if public_task.id not in self.failed_task_ids:
            self.failed_task_ids.add(public_task.id)
            self.failed_tasks.append(public_task)

    def _check_timeouts(self, current_time: Optional[float] = None):
        now = self.current_time if current_time is None else current_time
        for task in list(self.all_tasks):
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
                continue
            if task.deadline < now:
                self._mark_task_failed(task, now)

    def _handle_arrivals(self):
        # Compatibility hook kept for older scripts. Arrivals are handled inside
        # `_tick_physics`, so this method intentionally stays empty.
        return None

    def _handle_charging(self):
        for station in self.stations.values():
            station._update_status(self.current_time)

    def _handle_task_timeouts(self):
        self._check_timeouts(self.current_time)

    def _tick_physics(
        self,
        verbose: bool = False,
        release_new_tasks: bool = True,
        allow_overtime: bool = False,
    ):
        # 小白说明：
        # duration 只表示“新任务出现多久”，不是“强行立刻结算”的时间。
        # 正常阶段到 duration 就停止生成新任务；收尾阶段 allow_overtime=True，
        # 车辆继续跑，已有任务继续完成或等到 3 小时存活期结束后自然失败。
        if self.current_time >= self.duration and not allow_overtime:
            return

        if release_new_tasks:
            self._release_new_tasks()

        self.graph.set_current_time(self.current_time)
        for station in self.stations.values():
            station._update_status(self.current_time)

        end_time = self.current_time + self.time_step if allow_overtime else min(self.duration, self.current_time + self.time_step)
        for vehicle in self.vehicles:
            self._progress_vehicle(vehicle, end_time - self.current_time, end_time)

        self.current_time = end_time
        self.graph.set_current_time(self.current_time)
        for station in self.stations.values():
            station._update_status(self.current_time)
        self._check_timeouts(self.current_time)

    def _has_unsettled_public_tasks(self) -> bool:
        """True 表示还有公开任务没结算，不能立刻统计最终完成率。"""
        return any(
            task.parent_id is None and task.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED)
            for task in self.all_tasks
        )

    def _settle_existing_tasks(self, strategy: str, verbose: bool = False):
        # 小白说明：
        # 第一阶段结束后不再生成新订单，只处理已经出现的订单。
        # 最晚等到“最后一个任务 deadline + 一个步长”，这样 pending 要么完成，
        # 要么自然超时失败，不会因为仿真截断被错误留在 pending 里。
        public_tasks = [task for task in self.all_tasks if task.parent_id is None]
        if not public_tasks:
            return

        latest_deadline = max(float(task.deadline) for task in public_tasks)
        settle_limit = latest_deadline + self.time_step

        while self._has_unsettled_public_tasks() and self.current_time < settle_limit:
            self._dispatch(strategy)
            self._record_stats()
            self._tick_physics(verbose=verbose, release_new_tasks=False, allow_overtime=True)
            if verbose and int(self.current_time) % 60 == 0:
                self._print_status()

        self._check_timeouts(settle_limit + 1e-6)

    def _send_to_depot(self, vehicle: Vehicle, current_time: float):
        path = self.graph.find_shortest_path(vehicle.current_position, self.graph.depot_id)
        if not path:
            return False
        vehicle.status = VehicleStatus.RETURNING
        vehicle.current_task = None
        vehicle.start_moving_to(self.graph.depot_id, path["distance"], path["travel_time"])
        return True

    def _assign_charging(
        self,
        vehicle: Vehicle,
        station_node,
        stations: Dict[int, ChargingStation] = None,
        graph: CityGraph = None,
        current_time: float = None,
    ):
        graph = graph or self.graph
        current_time = self.current_time if current_time is None else current_time
        node_id = station_node.node_id if hasattr(station_node, "node_id") else station_node
        path = graph.find_shortest_path(vehicle.current_position, node_id)
        if not path:
            return False
        vehicle.status = VehicleStatus.EN_ROUTE_TO_STATION
        vehicle.start_moving_to(node_id, path["distance"], path["travel_time"])
        vehicle.current_station_id = node_id
        vehicle.charging_target = vehicle.max_battery
        return True

    def _assign_task(
        self,
        vehicle: Vehicle,
        task: Task,
        graph: CityGraph = None,
        current_time: float = None,
        *args,
        **kwargs,
    ):
        graph = graph or self.graph
        current_time = self.current_time if current_time is None else current_time

        if task.status != TaskStatus.PENDING:
            return False

        if vehicle.current_load < task.weight:
            if vehicle.current_position == self.graph.depot_id:
                vehicle.refill_cargo()
            else:
                self._send_to_depot(vehicle, current_time)
                return False

        feasible, reason, _ = vehicle.can_fulfill_mission(task, graph, self.stations)
        if not feasible:
            if reason == "battery_insufficient":
                best_station = self._find_best_generalized_station(vehicle)
                if best_station is not None:
                    self._assign_charging(vehicle, best_station, self.stations, graph, current_time)
            return False

        path = graph.find_shortest_path(vehicle.current_position, task.location_node)
        if not path:
            return False

        if not vehicle.load_cargo(task.weight):
            return False

        task.assign(vehicle.id, current_time)
        vehicle.assign_task(task)
        vehicle.status = VehicleStatus.EN_ROUTE_TO_TASK
        vehicle.has_activated = True
        vehicle.start_moving_to(task.location_node, path["distance"], path["travel_time"])
        return True

    def _find_best_generalized_station(self, vehicle: Vehicle) -> Optional[int]:
        required_charge = max(0.0, vehicle.max_battery - vehicle.current_battery)
        if required_charge <= 0:
            return None

        best_node = None
        best_cost = float("inf")
        for node_id, station in self.stations.items():
            distance = self.graph.get_distance(vehicle.current_position, node_id)
            if not vehicle.has_enough_battery(distance):
                continue
            cost, _ = vehicle.get_charging_cost(self.graph, station, self.current_time, required_charge)
            if cost < best_cost:
                best_cost = cost
                best_node = node_id
        return best_node

    def get_current_assignments(self) -> List[Tuple[Vehicle, Task]]:
        pairs = []
        for vehicle in self.vehicles:
            if vehicle.current_task is not None:
                pairs.append((vehicle, vehicle.current_task))
        return pairs

    def _expand_cooperative_tasks(self):
        idle_vehicles = [vehicle for vehicle in self.vehicles if vehicle.status == VehicleStatus.IDLE]
        pending = [task for task in self.all_tasks if task.status == TaskStatus.PENDING and task.parent_id is None]
        for vehicle, shadow_task in generate_cooperative_assignments(
            pending,
            idle_vehicles,
            self.graph,
            self.stations,
            config,
            self.current_time,
        ):
            if shadow_task.id not in self.tasks_by_id:
                self._register_task(shadow_task)
            self._assign_task(vehicle, shadow_task, self.graph, self.current_time)

    def _maybe_send_idle_vehicles_to_charge(self):
        for vehicle in self.vehicles:
            if vehicle.status != VehicleStatus.IDLE:
                continue
            if vehicle.current_battery >= vehicle.max_battery * 0.20:
                continue
            best_station = self._find_best_generalized_station(vehicle)
            if best_station is not None:
                self._assign_charging(vehicle, best_station)

    def _dispatch_nearest(self):
        idle = [vehicle for vehicle in self.vehicles if vehicle.status == VehicleStatus.IDLE]
        tasks = [task for task in self.all_tasks if task.status == TaskStatus.PENDING and task.parent_id is None]
        assigned_task_ids = set()

        for vehicle in sorted(idle, key=lambda item: item.current_battery):
            best_task = None
            best_distance = float("inf")
            for task in tasks:
                if task.id in assigned_task_ids:
                    continue
                feasible, _, _ = vehicle.can_fulfill_mission(task, self.graph, self.stations)
                if not feasible:
                    continue
                path = self.graph.find_shortest_path(vehicle.current_position, task.location_node)
                if path and path["distance"] < best_distance:
                    best_distance = path["distance"]
                    best_task = task
            if best_task is not None and self._assign_task(vehicle, best_task):
                assigned_task_ids.add(best_task.id)

    def _dispatch_max_weight(self):
        idle = [vehicle for vehicle in self.vehicles if vehicle.status == VehicleStatus.IDLE]
        available = set(vehicle.id for vehicle in idle)
        tasks = sorted(
            [task for task in self.all_tasks if task.status == TaskStatus.PENDING and task.parent_id is None],
            key=lambda task: (-task.weight, task.deadline),
        )

        for task in tasks:
            best_vehicle = None
            best_distance = float("inf")
            for vehicle in idle:
                if vehicle.id not in available:
                    continue
                feasible, _, _ = vehicle.can_fulfill_mission(task, self.graph, self.stations)
                if not feasible:
                    continue
                path = self.graph.find_shortest_path(vehicle.current_position, task.location_node)
                if path and path["distance"] < best_distance:
                    best_distance = path["distance"]
                    best_vehicle = vehicle
            if best_vehicle is not None and self._assign_task(best_vehicle, task):
                available.discard(best_vehicle.id)

    def _dispatch_regret(self):
        idle = [vehicle for vehicle in self.vehicles if vehicle.status == VehicleStatus.IDLE]
        available = {vehicle.id: vehicle for vehicle in idle}
        tasks = [task for task in self.all_tasks if task.status == TaskStatus.PENDING and task.parent_id is None]

        while available and tasks:
            best_pair = None
            best_regret = -float("inf")

            for task in tasks:
                costs = []
                for vehicle in available.values():
                    cost = vehicle.calculate_insertion_cost(task, self.graph)
                    if np.isfinite(cost):
                        costs.append((cost, vehicle))
                if not costs:
                    continue
                costs.sort(key=lambda item: item[0])
                regret = costs[1][0] - costs[0][0] if len(costs) > 1 else 50.0
                if regret > best_regret:
                    best_regret = regret
                    best_pair = (costs[0][1], task)

            if best_pair is None:
                break
            vehicle, task = best_pair
            if self._assign_task(vehicle, task):
                available.pop(vehicle.id, None)
                tasks.remove(task)
            else:
                available.pop(vehicle.id, None)

    def _apply_dispatch_commands(self, task_cmds, charge_cmds):
        assigned_vehicle_ids = set()
        assigned_task_ids = set()

        for vehicle, station in charge_cmds:
            if vehicle.status != VehicleStatus.IDLE or vehicle.id in assigned_vehicle_ids:
                continue
            if self._assign_charging(vehicle, station, self.stations, self.graph, self.current_time):
                assigned_vehicle_ids.add(vehicle.id)

        for vehicle, task in task_cmds:
            if vehicle.status != VehicleStatus.IDLE:
                continue
            if vehicle.id in assigned_vehicle_ids or task.id in assigned_task_ids:
                continue
            if task.status != TaskStatus.PENDING:
                continue
            if self._assign_task(vehicle, task, self.graph, self.current_time):
                assigned_vehicle_ids.add(vehicle.id)
                assigned_task_ids.add(task.id)

    def _dispatch_meta_heuristic(self):
        idle = [vehicle for vehicle in self.vehicles if vehicle.status == VehicleStatus.IDLE]
        tasks = [task for task in self.all_tasks if task.status == TaskStatus.PENDING and task.parent_id is None]
        task_cmds, charge_cmds = dispatch_meta_heuristic(
            idle,
            tasks,
            self.graph,
            self.stations,
            self.current_time,
        )
        self._apply_dispatch_commands(task_cmds, charge_cmds)

    def _dispatch_hyper_heuristic(self):
        idle = [vehicle for vehicle in self.vehicles if vehicle.status == VehicleStatus.IDLE]
        tasks = [task for task in self.all_tasks if task.status == TaskStatus.PENDING and task.parent_id is None]
        task_cmds, charge_cmds, self.hyper_state = dispatch_hyper_heuristic(
            idle,
            tasks,
            self.graph,
            self.stations,
            self.current_time,
            hyper_state=self.hyper_state,
        )
        self._apply_dispatch_commands(task_cmds, charge_cmds)

    def _dispatch(self, strategy: str):
        self._expand_cooperative_tasks()
        self._maybe_send_idle_vehicles_to_charge()

        strategy = strategy.upper()
        if strategy == "NEAREST":
            self._dispatch_nearest()
        elif strategy == "MAX_WEIGHT":
            self._dispatch_max_weight()
        elif strategy in {"META_HEURISTIC", "GENETIC", "META-HEURISTIC"}:
            self._dispatch_meta_heuristic()
        elif strategy in {"HYPER_HEURISTIC", "HYPER", "HYPER-HEURISTIC"}:
            self._dispatch_hyper_heuristic()
        elif strategy == "REGRET":
            self._dispatch_regret()
        else:
            self._dispatch_regret()

    def _print_status(self):
        public_tasks = [task for task in self.all_tasks if task.parent_id is None]
        pending = len([task for task in public_tasks if task.status == TaskStatus.PENDING])
        completed = len([task for task in public_tasks if task.status == TaskStatus.COMPLETED])
        failed = len([task for task in public_tasks if task.status == TaskStatus.FAILED])
        print(
            f"Time: {self.current_time:.0f} min | Pending: {pending} | "
            f"Completed: {completed} | Failed: {failed}"
        )

    def _print_final_results(self, results: Dict):
        print("\n" + "=" * 60)
        print("SIMULATION COMPLETE")
        print("=" * 60)
        print(f"Strategy: {results['strategy']}")
        print(f"Total Tasks: {results['total_tasks']}")
        print(f"Completed: {results['completed_tasks']}")
        print(f"Failed: {results['failed_tasks']}")
        print(f"Total Cost: {results['total_cost']:.2f}")
        print("=" * 60 + "\n")

    def run(self, strategy: str = "NEAREST", verbose: bool = True) -> Dict:
        self._reset()
        self.bootstrap_tasks(max(2, self.num_vehicles // 2))

        while self.current_time < self.duration:
            self._dispatch(strategy)
            self._record_stats()
            self._tick_physics(verbose=verbose, release_new_tasks=True)
            if verbose and int(self.current_time) % 60 == 0:
                self._print_status()

        self._settle_existing_tasks(strategy, verbose=verbose)
        public_tasks = [task for task in self.all_tasks if task.parent_id is None]
        results = calculate_total_score(public_tasks, self.vehicles)
        results["strategy"] = strategy
        results["total_tasks"] = len(public_tasks)
        results["history"] = self.history
        results["completed_tasks_objects"] = [task for task in public_tasks if task.status == TaskStatus.COMPLETED]
        if verbose:
            self._print_final_results(results)
        return results

    def step_for_rl(self, action_idx: int):
        """
        Compatibility wrapper for old scripts.

        The rebuilt MARL environment no longer relies on this method, but we
        keep a compact version so older experiments do not crash immediately.
        """
        metrics_before = calculate_total_score(
            [task for task in self.all_tasks if task.parent_id is None],
            self.vehicles,
        )
        if action_idx == 1:
            self._dispatch("NEAREST")
        elif action_idx == 2:
            self._dispatch("MAX_WEIGHT")
        else:
            self._dispatch("REGRET")
        self._tick_physics(release_new_tasks=True)
        metrics_after = calculate_total_score(
            [task for task in self.all_tasks if task.parent_id is None],
            self.vehicles,
        )
        reward = metrics_before["total_cost"] - metrics_after["total_cost"]
        done = self.current_time >= self.duration
        return reward, done

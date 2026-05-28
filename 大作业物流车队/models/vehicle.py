"""
Electric vehicle model used by both heuristic dispatch and MARL training.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional, TYPE_CHECKING, Tuple

import config

if TYPE_CHECKING:
    from .station import ChargingStation
    from .task import Task


class VehicleStatus(Enum):
    IDLE = "IDLE"
    EN_ROUTE_TO_TASK = "EN_ROUTE_TO_TASK"
    EN_ROUTE_TO_STATION = "EN_ROUTE_TO_STATION"
    CHARGING = "CHARGING"
    DELIVERING = "DELIVERING"
    RETURNING = "RETURNING"


class Vehicle:
    """
    Battery-electric logistics vehicle.

    `current_load` is modeled as remaining deliverable cargo inventory. The
    vehicle leaves the depot with a full load and consumes cargo when tasks are
    assigned; returning to the depot refills it to `max_capacity`.
    """

    def __init__(
        self,
        vehicle_id: int,
        max_battery: float = 60.0,
        max_capacity: float = 500.0,
        consumption_rate: float = 0.2,
        speed: float = 40.0,
    ):
        self.id = vehicle_id
        self.max_battery = float(max_battery)
        self.current_battery = float(max_battery)
        self.max_capacity = float(max_capacity)
        self.current_load = float(max_capacity)
        self.consumption_rate = float(consumption_rate)
        self.speed = float(speed)

        self.engine = None

        self.current_position = 0
        self.status = VehicleStatus.IDLE
        self.assigned_tasks: List["Task"] = []
        self.current_task: Optional["Task"] = None

        self.target_node: Optional[int] = None
        self.remaining_distance = 0.0
        self.remaining_time = 0.0
        self.travel_origin: Optional[int] = None

        self.total_distance_traveled = 0.0
        self.total_energy_consumed = 0.0
        self.total_energy_charged = 0.0
        self.total_charge_cost = 0.0
        self.completed_tasks = 0
        self.has_activated = False

        self.charging_target = 0.0
        self.current_station_id: Optional[int] = None
        self.current_charge_cost = 0.0
        self.route_history = [0]

    def can_carry(self, weight: float) -> bool:
        return weight <= self.current_load

    def get_available_capacity(self) -> float:
        return self.current_load

    def has_enough_battery(self, distance: float) -> bool:
        return self.current_battery >= distance * self.consumption_rate

    def can_reach(self, distance: float) -> bool:
        return self.has_enough_battery(distance)

    def get_range(self) -> float:
        if self.consumption_rate <= 0:
            return float("inf")
        return self.current_battery / self.consumption_rate

    def consume_battery(self, distance: float) -> float:
        energy = max(0.0, distance) * self.consumption_rate
        actual = min(energy, self.current_battery)
        self.current_battery -= actual
        self.total_energy_consumed += actual
        self.total_distance_traveled += max(0.0, distance)
        return actual

    def charge(self, amount: float, money_cost: Optional[float] = None) -> float:
        delta = min(max(0.0, amount), self.max_battery - self.current_battery)
        self.current_battery += delta
        self.total_energy_charged += delta
        if money_cost is None:
            money_cost = delta * getattr(config, "CHARGING_COST_PER_KWH", 0.0)
        self.total_charge_cost += max(0.0, money_cost)
        self.current_charge_cost = max(0.0, money_cost)
        return delta

    def load_cargo(self, weight: float) -> bool:
        if not self.can_carry(weight):
            return False
        self.current_load -= weight
        return True

    def unload_cargo(self, weight: float) -> float:
        unloaded = min(weight, self.max_capacity - self.current_load)
        self.current_load += unloaded
        return unloaded

    def assign_task(self, task: "Task"):
        self.assigned_tasks.append(task)
        self.current_task = task
        task.assigned_vehicle = self.id

    def start_moving_to(self, target_node: int, distance: float, travel_time: float):
        self.travel_origin = self.current_position
        self.target_node = target_node
        self.remaining_distance = max(0.0, distance)
        self.remaining_time = max(0.0, travel_time)

    def is_idle(self) -> bool:
        if self.status != VehicleStatus.IDLE:
            return False
        min_battery = (config.MIN_BATTERY_FOR_DEPARTURE / 100.0) * self.max_battery
        return self.current_battery >= min_battery

    def is_busy(self) -> bool:
        return not self.is_idle()

    def get_battery_percentage(self) -> float:
        if self.max_battery <= 0:
            return 0.0
        return (self.current_battery / self.max_battery) * 100.0

    def reset_for_new_simulation(self):
        self.current_battery = self.max_battery
        self.current_load = self.max_capacity
        self.current_position = 0
        self.status = VehicleStatus.IDLE
        self.assigned_tasks = []
        self.current_task = None
        self.target_node = None
        self.remaining_distance = 0.0
        self.remaining_time = 0.0
        self.travel_origin = None
        self.total_distance_traveled = 0.0
        self.total_energy_consumed = 0.0
        self.total_energy_charged = 0.0
        self.total_charge_cost = 0.0
        self.completed_tasks = 0
        self.has_activated = False
        self.charging_target = 0.0
        self.current_station_id = None
        self.current_charge_cost = 0.0
        self.route_history = [0]

    def can_fulfill_mission(self, task: "Task", graph, stations) -> Tuple[bool, str, dict]:
        if task.weight > self.current_load:
            return False, "load_insufficient", {
                "required_load": task.weight,
                "current_load": self.current_load,
            }

        path_to_task = graph.find_shortest_path(self.current_position, task.location_node)
        if not path_to_task:
            return False, "unreachable", {"from": self.current_position, "to": task.location_node}

        nearest_station, dist_to_station = graph.find_nearest_station(task.location_node)
        dist_to_depot = graph.get_distance(task.location_node, graph.depot_id)
        fallback_exit = min(dist_to_station, dist_to_depot)
        total_distance = path_to_task["distance"] + fallback_exit
        required_energy = total_distance * self.consumption_rate * config.BATTERY_SAFETY_MARGIN

        if self.current_battery < required_energy:
            return False, "battery_insufficient", {
                "required_energy": required_energy,
                "current_battery": self.current_battery,
            }

        return True, "all_ok", {
            "distance_to_task": path_to_task["distance"],
            "distance_after_task": fallback_exit,
            "required_energy": required_energy,
        }

    def get_charging_cost(
        self,
        graph,
        station: "ChargingStation",
        current_time: float,
        required_charge_kwh: float,
    ) -> Tuple[float, float]:
        path = graph.find_shortest_path(self.current_position, station.node_id)
        if not path:
            return float("inf"), float("inf")

        travel_time = path["travel_time"]
        distance = path["distance"]
        arrival_time = current_time + travel_time
        wait_time = station.get_waiting_time(arrival_time)
        service_time = station.get_service_time(required_charge_kwh)
        money_cost = station.get_service_cost(required_charge_kwh, arrival_time)

        time_equivalent = distance + config.QUEUE_TIME_PENALTY_WEIGHT * wait_time
        monetary_equivalent = money_cost / max(config.COST_PER_KM, 1e-6)
        return time_equivalent + monetary_equivalent, travel_time + wait_time + service_time

    def refill_cargo(self):
        self.current_load = self.max_capacity

    def calculate_insertion_cost(self, task: "Task", graph) -> float:
        feasible, _, detail = self.can_fulfill_mission(task, graph, {})
        if not feasible:
            return float("inf")

        path = graph.find_shortest_path(self.current_position, task.location_node)
        if not path:
            return float("inf")

        urgency_penalty = max(0.0, path["travel_time"] - task.get_time_remaining(
            getattr(self.engine, "current_time", 0.0)
        ))
        return (
            path["distance"]
            + 0.5 * path["travel_time"]
            + 3.0 * urgency_penalty
            + (task.weight / max(self.max_capacity, 1e-6)) * 10.0
        )

    def __repr__(self):
        return (
            f"Vehicle(id={self.id}, pos={self.current_position}, "
            f"battery={self.current_battery:.1f}/{self.max_battery:.1f}, "
            f"load={self.current_load:.1f}/{self.max_capacity:.1f}, "
            f"status={self.status.value})"
        )

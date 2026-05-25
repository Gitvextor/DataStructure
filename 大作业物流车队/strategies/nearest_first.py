"""Nearest-task-first baseline."""

from __future__ import annotations

from typing import Dict, List, Tuple

from models.task import Task
from models.vehicle import Vehicle


def dispatch_nearest_first(
    idle_vehicles: List[Vehicle],
    pending_tasks: List[Task],
    graph,
    stations: Dict,
    current_time: float,
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    task_assignments: List[Tuple[Vehicle, Task]] = []
    charging_assignments: List[Tuple[Vehicle, int]] = []
    assigned_task_ids = set()

    for vehicle in sorted(idle_vehicles, key=lambda item: item.current_battery):
        best_task = None
        best_distance = float("inf")
        for task in pending_tasks:
            if task.id in assigned_task_ids or task.status.name != "PENDING":
                continue
            feasible, _, _ = vehicle.can_fulfill_mission(task, graph, stations)
            if not feasible:
                continue
            path = graph.find_shortest_path(vehicle.current_position, task.location_node)
            if path and path["distance"] < best_distance:
                best_distance = path["distance"]
                best_task = task
        if best_task is not None:
            task_assignments.append((vehicle, best_task))
            assigned_task_ids.add(best_task.id)
        else:
            best_station = _find_best_station(vehicle, graph, stations, current_time)
            if best_station is not None and vehicle.current_battery < vehicle.max_battery * 0.8:
                charging_assignments.append((vehicle, best_station))

    return task_assignments, charging_assignments


def _find_best_station(vehicle: Vehicle, graph, stations: Dict, current_time: float):
    best_node = None
    best_cost = float("inf")
    required_charge = max(0.0, vehicle.max_battery - vehicle.current_battery)
    for node_id, station in stations.items():
        distance = graph.get_distance(vehicle.current_position, node_id)
        if not vehicle.has_enough_battery(distance):
            continue
        cost, _ = vehicle.get_charging_cost(graph, station, current_time, required_charge)
        if cost < best_cost:
            best_cost = cost
            best_node = node_id
    return best_node

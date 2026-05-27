"""Maximum-weight-first baseline."""

from __future__ import annotations

from typing import Dict, List, Tuple

from models.task import Task
from models.vehicle import Vehicle


def dispatch_max_weight_first(
    idle_vehicles: List[Vehicle],
    pending_tasks: List[Task],
    graph,
    stations: Dict,
    current_time: float,
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    task_assignments: List[Tuple[Vehicle, Task]] = []
    charging_assignments: List[Tuple[Vehicle, int]] = []
    assigned_vehicle_ids = set()

    for task in sorted(pending_tasks, key=lambda item: (-item.weight, item.deadline)):
        if task.status.name != "PENDING":
            continue
        best_vehicle = None
        best_distance = float("inf")
        for vehicle in idle_vehicles:
            if vehicle.id in assigned_vehicle_ids:
                continue
            feasible, _, _ = vehicle.can_fulfill_mission(task, graph, stations)
            if not feasible:
                continue
            path = graph.find_shortest_path(vehicle.current_position, task.location_node)
            if path and path["distance"] < best_distance:
                best_vehicle = vehicle
                best_distance = path["distance"]
        if best_vehicle is not None:
            task_assignments.append((best_vehicle, task))
            assigned_vehicle_ids.add(best_vehicle.id)

    for vehicle in idle_vehicles:
        if vehicle.id in assigned_vehicle_ids:
            continue
        if vehicle.current_battery < vehicle.max_battery * 0.25:
            best_station = _find_best_station(vehicle, graph, stations, current_time)
            if best_station is not None:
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

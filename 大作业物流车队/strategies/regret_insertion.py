"""Regret-insertion baseline kept as the main heuristic reference."""

from __future__ import annotations

from typing import Dict, List, Tuple

from models.task import Task
from models.vehicle import Vehicle


def dispatch_regret_insertion(
    idle_vehicles: List[Vehicle],
    pending_tasks: List[Task],
    graph,
    stations: Dict,
    current_time: float,
) -> Tuple[List[Tuple[Vehicle, Task]], List[Tuple[Vehicle, int]]]:
    task_assignments: List[Tuple[Vehicle, Task]] = []
    charging_assignments: List[Tuple[Vehicle, int]] = []
    available = {vehicle.id: vehicle for vehicle in idle_vehicles}
    tasks = [task for task in pending_tasks if task.status.name == "PENDING"]

    while available and tasks:
        best_pair = None
        best_regret = -float("inf")

        for task in tasks:
            candidates = []
            for vehicle in available.values():
                cost = vehicle.calculate_insertion_cost(task, graph)
                if cost != float("inf"):
                    candidates.append((cost, vehicle))
            if not candidates:
                continue
            candidates.sort(key=lambda item: item[0])
            regret = candidates[1][0] - candidates[0][0] if len(candidates) > 1 else 50.0
            if regret > best_regret:
                best_regret = regret
                best_pair = (candidates[0][1], task)

        if best_pair is None:
            break
        vehicle, task = best_pair
        task_assignments.append((vehicle, task))
        available.pop(vehicle.id, None)
        tasks.remove(task)

    for vehicle in available.values():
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

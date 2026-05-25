"""
Helpers for splitting oversized tasks into cooperative sub-tasks.

This module is intentionally small because the main focus of the project is the
MARL policy. The engine calls these helpers only when a task exceeds the
capacity of one vehicle.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from models.task import Task
from models.vehicle import Vehicle


def get_estimated_arrival_time(vehicle: Vehicle, task: Task, graph, current_time: float) -> float:
    path = graph.find_shortest_path(vehicle.current_position, task.location_node)
    if not path:
        return float("inf")
    return current_time + path["travel_time"]


def generate_cooperative_assignments(
    pending_tasks: List[Task],
    idle_vehicles: List[Vehicle],
    graph,
    stations: Dict,
    config_module,
    current_time: float,
) -> List[Tuple[Vehicle, Task]]:
    """
    Return `(vehicle, shadow_task)` pairs for oversized parent tasks.

    The engine is responsible for inserting the returned shadow tasks into its
    task registry and for updating the parent task.
    """

    if not getattr(config_module, "ALLOW_TASK_COOPERATION", True):
        return []

    if not idle_vehicles:
        return []

    max_single_capacity = max(vehicle.max_capacity for vehicle in idle_vehicles)
    results: List[Tuple[Vehicle, Task]] = []
    used_vehicle_ids = set()

    oversized_tasks = [
        task
        for task in pending_tasks
        if task.is_pending()
        and task.parent_id is None
        and task.weight > max_single_capacity
        and not task.shadow_tasks
    ]
    oversized_tasks.sort(key=lambda task: (task.deadline, -task.weight))

    for parent_task in oversized_tasks:
        required = math.ceil(parent_task.weight / max_single_capacity)
        candidates = [vehicle for vehicle in idle_vehicles if vehicle.id not in used_vehicle_ids]
        if len(candidates) < required:
            continue

        candidates.sort(key=lambda vehicle: graph.get_travel_time(vehicle.current_position, parent_task.location_node))
        selected = candidates[:required]
        split_weight = parent_task.weight / required

        parent_task.is_cooperative = True
        for idx, vehicle in enumerate(selected, start=1):
            shadow_task = Task(
                task_id=f"{parent_task.id}_sub{idx}",
                generation_time=parent_task.generation_time,
                location_node=parent_task.location_node,
                weight=split_weight,
                deadline=parent_task.deadline,
                x=parent_task.x,
                y=parent_task.y,
            )
            shadow_task.is_cooperative = True
            shadow_task.parent_id = parent_task.id
            parent_task.assign_shadow_task(shadow_task.id)
            results.append((vehicle, shadow_task))
            used_vehicle_ids.add(vehicle.id)

    return results

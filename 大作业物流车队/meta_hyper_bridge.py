"""
Bridge helpers for meta-heuristic and hyper-heuristic dispatch.

This module keeps the original algorithm implementations intact and only
adapts their inputs/outputs to the current authoritative dynamic simulator
under `大作业物流车队/`.
"""

from __future__ import annotations

import os
import sys
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple


CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
ALGORITHMS_DIR = os.path.join(ROOT_DIR, "algorithms")

if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)
if ALGORITHMS_DIR not in sys.path:
    sys.path.append(ALGORITHMS_DIR)

from algorithms.hyperheuristics.optimized_hyper import (  # noqa: E402
    AdaptiveSelector,
    HeuristicWrapper,
    dispatch_hyper_heuristic as dispatch_optimized_hyper,
)
from algorithms.metaheuristics.ant_colony import dispatch_ant_colony  # noqa: E402
from algorithms.metaheuristics.genetic_algorithm import dispatch_genetic_algorithm  # noqa: E402
from algorithms.metaheuristics.particle_swarm import dispatch_particle_swarm  # noqa: E402
from algorithms.metaheuristics.simulated_annealing import dispatch_simulated_annealing  # noqa: E402


def _find_best_generalized_station(vehicle, graph, stations, current_time: float) -> Optional[int]:
    required_charge = max(0.0, vehicle.max_battery - vehicle.current_battery)
    if required_charge <= 0:
        return None

    best_node = None
    best_cost = float("inf")
    for node_id, station in stations.items():
        distance = graph.get_distance(vehicle.current_position, node_id)
        if not vehicle.has_enough_battery(distance):
            continue
        cost, _ = vehicle.get_charging_cost(graph, station, current_time, required_charge)
        if cost < best_cost:
            best_cost = cost
            best_node = node_id
    return best_node


def _dispatch_nearest_wrapper(
    idle_vehicles,
    pending_tasks,
    graph,
    stations,
    current_time: float,
):
    task_assignments = []
    charging_assignments = []
    assigned_task_ids = set()

    for vehicle in sorted(idle_vehicles, key=lambda item: item.current_battery):
        best_task = None
        best_distance = float("inf")
        for task in pending_tasks:
            if task.id in assigned_task_ids:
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
        elif vehicle.current_battery < vehicle.max_battery * 0.90:
            best_station = _find_best_generalized_station(vehicle, graph, stations, current_time)
            if best_station is not None:
                charging_assignments.append((vehicle, best_station))

    return task_assignments, charging_assignments


def _dispatch_max_weight_wrapper(
    idle_vehicles,
    pending_tasks,
    graph,
    stations,
    current_time: float,
):
    task_assignments = []
    charging_assignments = []
    available = {vehicle.id for vehicle in idle_vehicles}
    tasks = sorted(pending_tasks, key=lambda task: (-task.weight, task.deadline))

    for task in tasks:
        best_vehicle = None
        best_distance = float("inf")
        for vehicle in idle_vehicles:
            if vehicle.id not in available:
                continue
            feasible, _, _ = vehicle.can_fulfill_mission(task, graph, stations)
            if not feasible:
                continue
            path = graph.find_shortest_path(vehicle.current_position, task.location_node)
            if path and path["distance"] < best_distance:
                best_distance = path["distance"]
                best_vehicle = vehicle

        if best_vehicle is not None:
            task_assignments.append((best_vehicle, task))
            available.discard(best_vehicle.id)

    for vehicle in idle_vehicles:
        if vehicle.id not in available:
            continue
        if vehicle.current_battery < vehicle.max_battery * 0.90:
            best_station = _find_best_generalized_station(vehicle, graph, stations, current_time)
            if best_station is not None:
                charging_assignments.append((vehicle, best_station))

    return task_assignments, charging_assignments


def _dispatch_regret_wrapper(
    idle_vehicles,
    pending_tasks,
    graph,
    stations,
    current_time: float,
):
    task_assignments = []
    charging_assignments = []
    available = {vehicle.id: vehicle for vehicle in idle_vehicles}
    tasks = list(pending_tasks)

    while available and tasks:
        best_pair = None
        best_regret = -float("inf")

        for task in tasks:
            costs = []
            for vehicle in available.values():
                cost = vehicle.calculate_insertion_cost(task, graph)
                if cost < float("inf"):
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
        task_assignments.append((vehicle, task))
        available.pop(vehicle.id, None)
        tasks.remove(task)

    for vehicle in available.values():
        if vehicle.current_battery < vehicle.max_battery * 0.90:
            best_station = _find_best_generalized_station(vehicle, graph, stations, current_time)
            if best_station is not None:
                charging_assignments.append((vehicle, best_station))

    return task_assignments, charging_assignments


def create_hyper_state():
    heuristics = [
        HeuristicWrapper("NEAREST", _dispatch_nearest_wrapper),
        HeuristicWrapper("MAX_WEIGHT", _dispatch_max_weight_wrapper),
        HeuristicWrapper("REGRET", _dispatch_regret_wrapper),
        HeuristicWrapper("GENETIC", dispatch_genetic_algorithm),
        HeuristicWrapper("SA", dispatch_simulated_annealing),
        HeuristicWrapper("PSO", dispatch_particle_swarm),
        HeuristicWrapper("ACO", dispatch_ant_colony),
    ]
    selector = AdaptiveSelector(heuristics)
    return SimpleNamespace(
        heuristics=heuristics,
        selector=selector,
        iteration=0,
        last_cost=None,
    )


def dispatch_meta_heuristic(
    idle_vehicles,
    pending_tasks,
    graph,
    stations,
    current_time: float,
):
    return dispatch_genetic_algorithm(idle_vehicles, pending_tasks, graph, stations, current_time)


def dispatch_hyper_heuristic(
    idle_vehicles,
    pending_tasks,
    graph,
    stations,
    current_time: float,
    hyper_state=None,
):
    if hyper_state is None:
        hyper_state = create_hyper_state()

    task_cmds, charge_cmds = dispatch_optimized_hyper(
        idle_vehicles,
        pending_tasks,
        graph,
        stations,
        current_time,
        mode="adaptive",
        hyper_instance=hyper_state,
    )
    return task_cmds, charge_cmds, hyper_state

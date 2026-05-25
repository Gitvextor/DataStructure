"""
Project-wide scoring functions.
"""

from __future__ import annotations

from typing import Dict, List

import config
from models.task import Task, TaskStatus
from models.vehicle import Vehicle


def calculate_total_score(all_tasks: List[Task], vehicles: List[Vehicle]) -> Dict:
    """
    Compute the project score/cost summary.

    Only public tasks should be passed in by callers. If shadow tasks are still
    present, they are ignored here to avoid double counting.
    """

    tasks = [task for task in all_tasks if task.parent_id is None]
    completed_tasks = [task for task in tasks if task.status == TaskStatus.COMPLETED]
    failed_tasks = [task for task in tasks if task.status == TaskStatus.FAILED]
    pending_tasks = [task for task in tasks if task.status == TaskStatus.PENDING]

    total_distance = sum(vehicle.total_distance_traveled for vehicle in vehicles)
    distance_cost = total_distance * config.COST_PER_KM

    total_energy_charged = sum(vehicle.total_energy_charged for vehicle in vehicles)
    charging_cost = sum(
        vehicle.total_charge_cost
        if vehicle.total_charge_cost is not None
        else vehicle.total_energy_charged * config.CHARGING_COST_PER_KWH
        for vehicle in vehicles
    )

    delay_penalty = sum(task.delay * config.DELAY_PENALTY_PER_MINUTE for task in completed_tasks if task.delay > 0)
    failure_penalty = (len(failed_tasks) + len(pending_tasks)) * config.FAILURE_PENALTY
    early_bonus = sum(
        task.early_completion * config.EARLY_BONUS_PER_MINUTE
        for task in completed_tasks
        if task.early_completion > 0
    )

    total_cost = distance_cost + charging_cost + delay_penalty + failure_penalty
    completion_rate = (len(completed_tasks) / len(tasks) * 100.0) if tasks else 0.0
    avg_delay = (
        sum(task.delay for task in completed_tasks if task.delay > 0)
        / max(1, len([task for task in completed_tasks if task.delay > 0]))
        if completed_tasks
        else 0.0
    )
    avg_battery_usage = (
        sum(vehicle.total_energy_consumed for vehicle in vehicles) / max(len(vehicles), 1)
        if vehicles
        else 0.0
    )

    return {
        "total_cost": total_cost,
        "distance_cost": distance_cost,
        "charging_cost": charging_cost,
        "delay_penalty": delay_penalty,
        "failure_penalty": failure_penalty,
        "early_bonus": early_bonus,
        "total_distance": total_distance,
        "total_energy_charged": total_energy_charged,
        "completed_tasks": len(completed_tasks),
        "failed_tasks": len(failed_tasks),
        "pending_tasks": len(pending_tasks),
        "completion_rate": completion_rate,
        "avg_delay": avg_delay,
        "avg_battery_usage": avg_battery_usage,
    }


def calculate_task_score(task: Task) -> float:
    if task.status == TaskStatus.FAILED:
        return -config.FAILURE_PENALTY
    if task.status != TaskStatus.COMPLETED:
        return 0.0

    score = 100.0 + task.weight * config.VALUE_PER_KG
    score += task.early_completion * config.EARLY_BONUS_PER_MINUTE
    score -= task.delay * config.DELAY_PENALTY_PER_MINUTE
    return max(0.0, score)


def compare_results(results_list: List[Dict]) -> Dict:
    comparison = {
        "strategies": [],
        "total_costs": [],
        "completion_rates": [],
        "avg_delays": [],
        "rankings": {},
    }

    for result in results_list:
        comparison["strategies"].append(result.get("strategy", "Unknown"))
        comparison["total_costs"].append(result.get("total_cost", 0.0))
        comparison["completion_rates"].append(result.get("completion_rate", 0.0))
        comparison["avg_delays"].append(result.get("avg_delay", 0.0))

    comparison["rankings"]["by_cost"] = [
        comparison["strategies"][idx]
        for idx in sorted(range(len(comparison["total_costs"])), key=lambda i: comparison["total_costs"][i])
    ]
    comparison["rankings"]["by_completion"] = [
        comparison["strategies"][idx]
        for idx in sorted(
            range(len(comparison["completion_rates"])),
            key=lambda i: comparison["completion_rates"][i],
            reverse=True,
        )
    ]
    return comparison

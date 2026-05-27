"""Scenario input helpers for fair dynamic-vs-Gurobi comparisons.

This module is intentionally additive: the normal random simulation path does
not depend on it.  A scenario JSON freezes the workload so dynamic strategies
and the static Gurobi solver can be compared on the same map, task list and
vehicle constraints.
"""

from __future__ import annotations

import json
import os
from typing import Dict, Iterable, List, Optional

import numpy as np

import config
from integration_common import resolve_fixed_map_path, resolve_runtime_path, to_project_relative_path


SCENARIO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenarios")

SCENARIO_SUITES = {
    "standard": {"small": 24, "medium": 45, "large": 72},
    "light": {"small": 9, "medium": 17, "large": 35},
}

BATTERY_PROFILES = {
    "stress": {"small": 6.0, "medium": 8.0, "large": 16.0},
    "realistic": {"small": 80.0, "medium": 80.0, "large": 80.0},
}


def _fmt_number(value: float) -> str:
    value = float(value)
    if value.is_integer():
        return str(int(value))
    return str(value).replace(".", "p")


def build_scenario_id(
    scale: str,
    suite: str,
    max_battery: float,
    seed: int = config.RANDOM_SEED,
    max_capacity: float = config.DEFAULT_MAX_CAPACITY,
    num_vehicles: Optional[int] = None,
) -> str:
    if num_vehicles is None:
        num_vehicles = int(config.SCALES[scale]["num_vehicles"])
    return (
        f"{suite}_{scale}_v{int(num_vehicles)}_b{_fmt_number(max_battery)}"
        f"_c{_fmt_number(max_capacity)}_seed{int(seed)}"
    )


def resolve_scenario_path(
    scale: str,
    suite: str,
    max_battery: float,
    seed: int = config.RANDOM_SEED,
    max_capacity: float = config.DEFAULT_MAX_CAPACITY,
    num_vehicles: Optional[int] = None,
) -> str:
    scenario_id = build_scenario_id(scale, suite, max_battery, seed, max_capacity, num_vehicles)
    return os.path.join(SCENARIO_DIR, f"{scenario_id}.json")


def resolve_gurobi_scenario_result_path(scenario_id: str) -> str:
    root = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(root, "gurobiOutput", f"gurobi_{scenario_id}_result.json")


def resolve_dynamic_scenario_result_path(strategy: str, scenario_id: str) -> str:
    root = os.path.dirname(os.path.abspath(__file__))
    safe_strategy = "".join(ch.lower() if ch.isalnum() else "_" for ch in strategy)
    return os.path.join(root, "resultOutput", "scenario", f"{safe_strategy}_{scenario_id}_result.json")


def load_scenario(path: str) -> Dict:
    with open(resolve_runtime_path(path), "r", encoding="utf-8") as file:
        payload = json.load(file)
    payload.setdefault("task_count", len(payload.get("tasks", [])))
    return payload


def _load_map_city_size(map_path: str) -> float:
    with open(resolve_runtime_path(map_path), "r", encoding="utf-8") as file:
        map_payload = json.load(file)
    return float(map_payload.get("city_size", config.CITY_SIZE))


def create_scenario(
    scale: str,
    suite: str,
    max_battery: float,
    *,
    seed: int = config.RANDOM_SEED,
    max_capacity: float = config.DEFAULT_MAX_CAPACITY,
    num_vehicles: Optional[int] = None,
    consumption_rate: float = config.DEFAULT_CONSUMPTION_RATE,
) -> Dict:
    if suite not in SCENARIO_SUITES:
        raise KeyError(f"Unknown scenario suite: {suite}")
    if scale not in config.SCALES:
        raise KeyError(f"Unknown scale: {scale}")

    scale_config = config.SCALES[scale]
    duration = float(scale_config["duration"])
    task_count = int(SCENARIO_SUITES[suite][scale])
    num_vehicles = int(num_vehicles if num_vehicles is not None else scale_config["num_vehicles"])
    map_path = resolve_fixed_map_path(scale)
    city_size = _load_map_city_size(map_path)

    # Use an independent RNG so scenario creation is not affected by strategy
    # internals such as GA/SA/PSO random choices.
    scale_offset = {"small": 101, "medium": 202, "large": 303}[scale]
    suite_offset = 0 if suite == "standard" else 10_000
    rng = np.random.default_rng(int(seed) + scale_offset + suite_offset)

    tick = float(getattr(config, "TIME_STEP", 5.0))
    latest_tick = max(0, int(duration // tick) - 1)
    generation_ticks = np.sort(rng.integers(0, latest_tick + 1, size=task_count))

    tasks: List[Dict] = []
    for task_id, tick_index in enumerate(generation_ticks, start=1):
        generation_time = float(tick_index * tick)
        x = float(rng.uniform(0, city_size))
        y = float(rng.uniform(0, city_size))
        weight = float(rng.uniform(config.MIN_TASK_WEIGHT, config.MAX_TASK_WEIGHT))
        deadline = float(
            generation_time
            + config.TASK_DEADLINE_BUFFER
            + rng.exponential(30.0)
        )
        tasks.append(
            {
                "task_id": int(task_id),
                "location_coords": [x, y],
                "weight": weight,
                "generation_time": generation_time,
                "deadline": deadline,
                "service_time": float(getattr(config, "TASK_SERVICE_TIME", 4.0)),
            }
        )

    scenario_id = build_scenario_id(scale, suite, max_battery, seed, max_capacity, num_vehicles)
    return {
        "scenario_id": scenario_id,
        "suite": suite,
        "scale": scale,
        "seed": int(seed),
        "map_path": to_project_relative_path(map_path),
        "duration": duration,
        "num_vehicles": num_vehicles,
        "max_battery": float(max_battery),
        "max_capacity": float(max_capacity),
        "consumption_rate": float(consumption_rate),
        "task_count": task_count,
        "tasks": tasks,
    }


def save_scenario(payload: Dict, path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
    return path


def ensure_scenario(
    scale: str,
    suite: str,
    max_battery: float,
    *,
    seed: int = config.RANDOM_SEED,
    max_capacity: float = config.DEFAULT_MAX_CAPACITY,
    num_vehicles: Optional[int] = None,
) -> str:
    path = resolve_scenario_path(scale, suite, max_battery, seed, max_capacity, num_vehicles)
    if os.path.exists(path):
        return path
    payload = create_scenario(
        scale,
        suite,
        max_battery,
        seed=seed,
        max_capacity=max_capacity,
        num_vehicles=num_vehicles,
    )
    return save_scenario(payload, path)


def ensure_default_scenarios(
    suites: Iterable[str] = ("standard", "light"),
    profiles: Iterable[str] = ("stress", "realistic"),
    seed: int = config.RANDOM_SEED,
) -> List[str]:
    paths: List[str] = []
    for suite in suites:
        for profile in profiles:
            for scale, battery in BATTERY_PROFILES[profile].items():
                paths.append(ensure_scenario(scale, suite, battery, seed=seed))
    return paths


def is_same_comparison_context(result_payload: Dict, scenario_payload: Dict) -> bool:
    checks = (
        "scenario_id",
        "scale",
        "map_path",
        "num_vehicles",
        "max_battery",
        "max_capacity",
        "consumption_rate",
        "task_count",
    )
    for key in checks:
        left = result_payload.get(key)
        right = scenario_payload.get(key)
        if isinstance(right, float) or isinstance(left, float):
            if abs(float(left or 0.0) - float(right or 0.0)) > 1e-6:
                return False
        elif str(left) != str(right):
            return False
    return True


if __name__ == "__main__":
    generated = ensure_default_scenarios()
    for path in generated:
        print(path)

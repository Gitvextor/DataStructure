"""Normalize teammate Gurobi JSON outputs for the GUI scenario comparison.

Usage:
    python normalize_gurobi_result.py gurobiOutput/gurobi_light_large_v16_b80_c260_seed42_result.json
    python normalize_gurobi_result.py --check gurobiOutput/gurobi_light_large_v16_b80_c260_seed42_result.json
    python normalize_gurobi_result.py --all

The script is intentionally a post-processing adapter.  It does not change the
core solver result such as routes, assignments, solve status, total distance or
score.  It only copies scenario input metadata and fills dashboard cost fields
that the GUI needs for fair comparison.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import config
from scenario_manager import SCENARIO_DIR, is_same_comparison_context, load_scenario


ROOT_DIR = Path(__file__).resolve().parent
GUROBI_OUTPUT_DIR = ROOT_DIR / "gurobiOutput"
SCENARIO_PATH = Path(SCENARIO_DIR)


SCENARIO_KEYS = (
    "scenario_id",
    "suite",
    "scale",
    "seed",
    "map_path",
    "duration",
    "num_vehicles",
    "max_battery",
    "max_capacity",
    "consumption_rate",
    "task_count",
)


def _number(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def _scenario_id_from_path(path: Path, payload: Dict[str, Any]) -> Optional[str]:
    existing = payload.get("scenario_id")
    if existing:
        return str(existing)

    name = path.name
    if name.startswith("gurobi_") and name.endswith("_result.json"):
        return name[len("gurobi_") : -len("_result.json")]
    if name.endswith("_result.json"):
        return name[: -len("_result.json")]
    return None


def _load_matching_scenario(path: Path, payload: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    scenario_id = _scenario_id_from_path(path, payload)
    if not scenario_id:
        return None, "无法从 JSON 或文件名识别 scenario_id"

    scenario_path = SCENARIO_PATH / f"{scenario_id}.json"
    if not scenario_path.exists():
        return None, f"找不到对应场景文件: {scenario_path}"

    return load_scenario(str(scenario_path)), ""


def _iter_events(charging_events: Any) -> Iterable[Dict[str, Any]]:
    if isinstance(charging_events, dict):
        for value in charging_events.values():
            if isinstance(value, list):
                for event in value:
                    if isinstance(event, dict):
                        yield event
            elif isinstance(value, dict):
                yield value
    elif isinstance(charging_events, list):
        for event in charging_events:
            if isinstance(event, dict):
                yield event


def _sum_charging_energy_and_cost(charging_events: Any) -> Tuple[float, float]:
    energy_keys = ("energy", "charged_energy", "charge_amount", "amount", "kwh")
    cost_keys = ("cost", "charging_cost", "price", "fee")
    total_energy = 0.0
    total_cost = 0.0

    for event in _iter_events(charging_events):
        for key in energy_keys:
            if key in event:
                total_energy += _number(event.get(key))
                break
        for key in cost_keys:
            if key in event:
                total_cost += _number(event.get(key))
                break

    return total_energy, total_cost


def _delay_penalty_from_tasks(task_results: Any) -> float:
    if not isinstance(task_results, list):
        return 0.0
    total_delay = 0.0
    for task in task_results:
        if not isinstance(task, dict):
            continue
        delay = task.get("delay", task.get("delay_time", task.get("lateness", 0.0)))
        total_delay += max(0.0, _number(delay))
    return total_delay * float(config.DELAY_PENALTY_PER_MINUTE)


def normalize_payload(payload: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(payload)

    for key in SCENARIO_KEYS:
        if key in scenario:
            normalized[key] = scenario[key]

    solve_status = str(normalized.get("solve_status") or normalized.get("status") or "").upper()
    normalized.setdefault("method", "GUROBI")
    if "strategy" not in normalized:
        normalized["strategy"] = "GUROBI 静态最优" if solve_status == "OPTIMAL" else "GUROBI 时间限制可行解"

    total_tasks = _int(
        normalized.get("total_tasks", normalized.get("task_count")),
        _int(scenario.get("task_count")),
    )
    completed_tasks = _int(
        normalized.get("completed_tasks"),
        _int(_number(normalized.get("completed_tasks_ratio")) * total_tasks),
    )

    if "failed_tasks" in normalized:
        failed_tasks = _int(normalized.get("failed_tasks"))
        pending_tasks = _int(
            normalized.get("pending_tasks"),
            max(total_tasks - completed_tasks - failed_tasks, 0),
        )
    else:
        pending_tasks = _int(normalized.get("pending_tasks"), 0)
        failed_tasks = max(total_tasks - completed_tasks - pending_tasks, 0)

    normalized["total_tasks"] = total_tasks
    normalized["completed_tasks"] = completed_tasks
    normalized["failed_tasks"] = failed_tasks
    normalized["pending_tasks"] = pending_tasks
    normalized["completion_rate"] = (
        round(completed_tasks / total_tasks * 100.0, 4) if total_tasks else 0.0
    )
    normalized["completed_tasks_ratio"] = (
        round(completed_tasks / total_tasks, 6) if total_tasks else 0.0
    )

    if "runtime" not in normalized and "solve_time_seconds" in normalized:
        normalized["runtime"] = _number(normalized.get("solve_time_seconds"))

    total_distance = _number(normalized.get("total_distance"))
    distance_cost = _number(normalized.get("distance_cost"))
    if distance_cost == 0.0 and total_distance > 0.0:
        distance_cost = total_distance * float(config.COST_PER_KM)
    normalized["distance_cost"] = distance_cost

    charging_cost = _number(normalized.get("charging_cost"))
    if charging_cost == 0.0:
        energy, event_cost = _sum_charging_energy_and_cost(normalized.get("charging_events"))
        if event_cost > 0.0:
            charging_cost = event_cost
        elif energy > 0.0:
            charging_cost = energy * float(config.CHARGING_COST_PER_KWH)
    normalized["charging_cost"] = charging_cost

    delay_penalty = _number(normalized.get("delay_penalty", normalized.get("delay_cost")))
    if delay_penalty == 0.0:
        delay_penalty = _delay_penalty_from_tasks(normalized.get("task_results"))
    normalized["delay_penalty"] = delay_penalty
    normalized["delay_cost"] = delay_penalty

    failure_penalty = _number(normalized.get("failure_penalty"))
    if failure_penalty == 0.0 and (failed_tasks + pending_tasks) > 0:
        failure_penalty = (failed_tasks + pending_tasks) * float(config.FAILURE_PENALTY)
    normalized["failure_penalty"] = failure_penalty

    if "total_cost" not in normalized:
        normalized["total_cost"] = distance_cost + charging_cost + delay_penalty + failure_penalty

    return normalized


def _missing_or_changed(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    keys = (
        "method",
        "strategy",
        "suite",
        "scale",
        "seed",
        "map_path",
        "duration",
        "num_vehicles",
        "max_battery",
        "max_capacity",
        "consumption_rate",
        "task_count",
        "completed_tasks",
        "failed_tasks",
        "pending_tasks",
        "completion_rate",
        "runtime",
        "distance_cost",
        "charging_cost",
        "delay_penalty",
        "failure_penalty",
        "total_cost",
    )
    changed = []
    for key in keys:
        if before.get(key) != after.get(key):
            changed.append(key)
    return changed


def process_file(path: Path, *, check_only: bool = False, backup: bool = True) -> bool:
    with path.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    scenario, error = _load_matching_scenario(path, payload)
    if scenario is None:
        print(f"[SKIP] {path.name}: {error}")
        return False

    normalized = normalize_payload(payload, scenario)
    changed = _missing_or_changed(payload, normalized)
    ok = is_same_comparison_context(normalized, scenario)

    print(f"[{'OK' if ok else 'WARN'}] {path.name}")
    print(f"  scenario_id: {normalized.get('scenario_id')}")
    print(f"  completed: {normalized.get('completed_tasks')}/{normalized.get('total_tasks')}")
    print(f"  status: {normalized.get('solve_status')} | runtime: {normalized.get('runtime')}")
    print(f"  total_distance: {normalized.get('total_distance')} | total_cost: {normalized.get('total_cost')}")
    print(f"  filled/changed fields: {', '.join(changed) if changed else '无'}")

    if not ok:
        print("  UI 校验仍未通过，请检查 scenario 字段。")
        return False

    if check_only:
        return True

    if backup:
        backup_path = path.with_suffix(path.suffix + ".bak")
        if not backup_path.exists():
            shutil.copy2(path, backup_path)
            print(f"  backup: {backup_path.name}")

    with path.open("w", encoding="utf-8") as file:
        json.dump(normalized, file, ensure_ascii=False, indent=2)
    print("  written: normalized JSON")
    return True


def collect_paths(args: argparse.Namespace) -> List[Path]:
    if args.all:
        return sorted(GUROBI_OUTPUT_DIR.glob("gurobi_*_result.json"))
    return [Path(item) for item in args.files]


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize Gurobi result JSON files for GUI comparison.")
    parser.add_argument("files", nargs="*", help="Gurobi result JSON files to normalize.")
    parser.add_argument("--all", action="store_true", help="Normalize every gurobi_*_result.json in gurobiOutput.")
    parser.add_argument("--check", action="store_true", help="Only print what would be filled; do not write files.")
    parser.add_argument("--no-backup", action="store_true", help="Do not create .bak before writing.")
    args = parser.parse_args()

    paths = collect_paths(args)
    if not paths:
        parser.error("请提供文件路径，或使用 --all")

    success = 0
    for path in paths:
        if not path.is_absolute():
            path = ROOT_DIR / path
        if not path.exists():
            print(f"[SKIP] {path}: 文件不存在")
            continue
        if process_file(path, check_only=args.check, backup=not args.no_backup):
            success += 1

    print(f"\n完成: {success}/{len(paths)} 个文件通过 UI 场景校验")
    return 0 if success == len(paths) else 1


if __name__ == "__main__":
    raise SystemExit(main())

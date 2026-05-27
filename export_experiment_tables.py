import csv
import json
import os
from typing import Dict, List

import config
from integration_common import REPORT_OUTPUT_DIR, resolve_result_path, resolve_runtime_path


SCALES = ("small", "medium", "large")
METHODS = (
    "NEAREST",
    "MAX_WEIGHT",
    "REGRET",
    "META_HEURISTIC",
    "HYPER_HEURISTIC",
    "MARL-PPO",
    "GUROBI",
)

FIELDNAMES = [
    "method",
    "scale",
    "num_vehicles",
    "battery_capacity",
    "vehicle_capacity",
    "duration_min",
    "duration_hour",
    "num_tasks",
    "completed_tasks",
    "failed_tasks",
    "pending_tasks",
    "completion_rate",
    "total_cost",
    "total_distance",
    "charging_cost",
    "distance_cost",
    "delay_cost",
    "failure_penalty",
    "runtime",
    "map_path",
    "result_file",
]


def _load_json(path: str) -> Dict:
    with open(resolve_runtime_path(path), "r", encoding="utf-8") as file:
        return json.load(file)


def _safe_float(payload: Dict, *keys: str) -> float:
    for key in keys:
        value = payload.get(key)
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def _safe_int(payload: Dict, key: str) -> int:
    value = payload.get(key)
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _scale_row(scale: str) -> Dict:
    scale_config = config.SCALES[scale]
    return {
        "scale": scale,
        "num_vehicles": int(scale_config["num_vehicles"]),
        "battery_capacity": float(config.DEFAULT_MAX_BATTERY),
        "vehicle_capacity": float(config.DEFAULT_MAX_CAPACITY),
        "duration_min": int(scale_config["duration"]),
        "duration_hour": float(scale_config["duration"]) / 60.0,
        "num_stations": int(scale_config["num_stations"]),
        "station_slots": int(scale_config.get("station_slots", config.DEFAULT_NUM_SLOTS)),
        "configured_num_tasks": int(scale_config.get("num_tasks", 0)),
    }


def _result_row(method: str, scale: str) -> Dict:
    result_path = resolve_result_path(method, scale)
    base = _scale_row(scale)
    row = {field: "" for field in FIELDNAMES}
    row.update({
        "method": method,
        "scale": scale,
        "num_vehicles": base["num_vehicles"],
        "battery_capacity": base["battery_capacity"],
        "vehicle_capacity": base["vehicle_capacity"],
        "duration_min": base["duration_min"],
        "duration_hour": base["duration_hour"],
        "result_file": os.path.relpath(result_path, start=os.path.dirname(os.path.abspath(__file__))),
    })

    if not os.path.exists(result_path):
        row["num_tasks"] = "missing"
        return row

    payload = _load_json(result_path)
    task_results = payload.get("task_results", [])
    row.update({
        "method": payload.get("method", method),
        "num_tasks": len(task_results) if task_results else _safe_int(payload, "total_tasks"),
        "completed_tasks": _safe_int(payload, "completed_tasks"),
        "failed_tasks": _safe_int(payload, "failed_tasks"),
        "pending_tasks": _safe_int(payload, "pending_tasks"),
        "completion_rate": round(_safe_float(payload, "completion_rate"), 4),
        "total_cost": round(_safe_float(payload, "total_cost", "objective_value"), 4),
        "total_distance": round(_safe_float(payload, "total_distance"), 4),
        "charging_cost": round(_safe_float(payload, "charging_cost"), 4),
        "distance_cost": round(_safe_float(payload, "distance_cost"), 4),
        "delay_cost": round(_safe_float(payload, "delay_cost", "delay_penalty"), 4),
        "failure_penalty": round(_safe_float(payload, "failure_penalty"), 4),
        "runtime": round(_safe_float(payload, "runtime"), 4),
        "map_path": payload.get("map_path", ""),
    })
    return row


def _write_csv(path: str, rows: List[Dict], fieldnames: List[str]):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def _markdown_table(rows: List[Dict]) -> str:
    headers = [
        "method",
        "scale",
        "num_vehicles",
        "duration_hour",
        "num_tasks",
        "completed_tasks",
        "failed_tasks",
        "pending_tasks",
        "completion_rate",
        "total_cost",
        "runtime",
    ]
    lines = [
        "# 实验结果汇总表",
        "",
        "说明：UI 中的 `RL_Agent` 对应本表中的 `MARL-PPO`。CSV 使用 UTF-8 BOM 编码，Excel 可直接打开。",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        values = [str(row.get(header, "")) for header in headers]
        lines.append("| " + " | ".join(values) + " |")
    lines.extend([
        "",
        "## 规模设置",
        "",
        "| scale | num_vehicles | battery_capacity | vehicle_capacity | duration_min | duration_hour | configured_num_tasks | station_slots |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for scale in SCALES:
        row = _scale_row(scale)
        lines.append(
            f"| {scale} | {row['num_vehicles']} | {row['battery_capacity']} | {row['vehicle_capacity']} | "
            f"{row['duration_min']} | {row['duration_hour']} | {row['configured_num_tasks']} | {row['station_slots']} |"
        )
    return "\n".join(lines) + "\n"


def export_tables() -> List[Dict]:
    output_dir = os.path.join(REPORT_OUTPUT_DIR, "experiment_tables")
    os.makedirs(output_dir, exist_ok=True)

    scale_rows = [_scale_row(scale) for scale in SCALES]
    _write_csv(
        os.path.join(output_dir, "scale_settings.csv"),
        scale_rows,
        [
            "scale",
            "num_vehicles",
            "battery_capacity",
            "vehicle_capacity",
            "duration_min",
            "duration_hour",
            "num_stations",
            "station_slots",
            "configured_num_tasks",
        ],
    )

    all_rows = []
    for method in METHODS:
        method_rows = [_result_row(method, scale) for scale in SCALES]
        all_rows.extend(method_rows)
        _write_csv(os.path.join(output_dir, f"{method}_results.csv"), method_rows, FIELDNAMES)

    _write_csv(os.path.join(output_dir, "all_algorithms_summary.csv"), all_rows, FIELDNAMES)
    with open(os.path.join(output_dir, "experiment_results_table.md"), "w", encoding="utf-8") as file:
        file.write(_markdown_table(all_rows))
    return all_rows


if __name__ == "__main__":
    rows = export_tables()
    print(f"[OK] Exported {len(rows)} experiment rows to integration_reports/experiment_tables")

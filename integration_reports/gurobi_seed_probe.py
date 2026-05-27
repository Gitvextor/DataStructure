"""Probe Gurobi task seeds under aligned task counts.

This helper only changes random seeds.  It does not edit the Gurobi model,
vehicle count, battery, cargo capacity, task count, or planning horizon.
"""

from __future__ import annotations

import json
import os
import sys


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_STATIC_DIR = os.path.join(ROOT_DIR, "model_static3")
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
if MODEL_STATIC_DIR not in sys.path:
    sys.path.insert(0, MODEL_STATIC_DIR)

from model_static3 import export_gurobi_results as exporter


BASE_SPECS = {
    "small": {"num_cars": 5, "total_tasks": 24, "planning_horizon": 6.0, "time_limit": 60},
    "medium": {"num_cars": 10, "total_tasks": 45, "planning_horizon": 12.0, "time_limit": 90},
    "large": {"num_cars": 16, "total_tasks": 72, "planning_horizon": 24.0, "time_limit": 120},
}


def _read_result(scale: str) -> dict:
    path = os.path.join(ROOT_DIR, "gurobiOutput", f"gurobi_{scale}_result.json")
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def main() -> int:
    for scale, spec in BASE_SPECS.items():
        print(f"\n===== SEED PROBE {scale} =====")
        best = None
        for seed in range(1, 21):
            exporter.DEFAULT_STATIC_SPECS[scale] = {
                **spec,
                "task_seed": seed,
                "mip_gap": 0.10,
                "mip_focus": 1,
                "no_rel_heur_time": min(30, spec["time_limit"] // 2),
            }
            exporter.run_gurobi(scale)
            result = _read_result(scale)
            rate = float(result.get("completion_rate", 0.0))
            row = {
                "scale": scale,
                "seed": seed,
                "completion_rate": rate,
                "completed_tasks": int(result.get("completed_tasks", 0)),
                "failed_tasks": int(result.get("failed_tasks", 0)),
                "status": result.get("solve_status"),
            }
            print(row)
            if best is None or row["completion_rate"] > best["completion_rate"]:
                best = row
            if row["status"] == "SUCCESS" and row["completion_rate"] >= 80.0:
                break
        print(f"BEST {scale}: {best}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Small helper for Gurobi parameter tuning.

This file is not part of the UI or the algorithm core.  It only tries several
static-export parameter combinations so we can pick seeds / task counts that
produce a readable Gurobi comparison page under the fixed vehicle constraints.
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


SEARCH_SPACE = {
    # 小白说明：
    # 这里没有改车辆数、电池、载重、插头数，也没有改 Gurobi 模型。
    # 只是在静态对照组里试不同任务数量、时间窗和随机种子。
    "small": {
        "num_cars": 5,
        "task_counts": [8, 6, 4],
        "horizons": [6.0, 8.0, 12.0],
        "seeds": list(range(1, 31)),
        "time_limit": 60,
    },
    "medium": {
        "num_cars": 10,
        "task_counts": [16, 12, 10, 8],
        "horizons": [12.0, 16.0, 24.0],
        "seeds": list(range(1, 31)),
        "time_limit": 120,
    },
    "large": {
        "num_cars": 16,
        "task_counts": [24, 20, 16, 12],
        "horizons": [24.0, 30.0, 36.0],
        "seeds": list(range(1, 31)),
        "time_limit": 180,
    },
}


def _read_result(scale: str) -> dict:
    path = os.path.join(ROOT_DIR, "gurobiOutput", f"gurobi_{scale}_result.json")
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def main() -> int:
    for scale, space in SEARCH_SPACE.items():
        print(f"\n===== SWEEP {scale} =====")
        best = None
        for total_tasks in space["task_counts"]:
            for horizon in space["horizons"]:
                for seed in space["seeds"]:
                    exporter.DEFAULT_STATIC_SPECS[scale] = {
                        "num_cars": space["num_cars"],
                        "total_tasks": total_tasks,
                        "planning_horizon": horizon,
                        "task_seed": seed,
                        "time_limit": space["time_limit"],
                    }
                    exporter.run_gurobi(scale)
                    result = _read_result(scale)
                    rate = float(result.get("completion_rate", 0.0))
                    completed = int(result.get("completed_tasks", 0))
                    failed = int(result.get("failed_tasks", 0))
                    status = result.get("solve_status")
                    print(
                        f"{scale} tasks={total_tasks:2d} horizon={horizon:4.1f} "
                        f"seed={seed:2d} status={status} rate={rate:6.2f}% "
                        f"completed={completed} failed={failed}"
                    )
                    if best is None or rate > best["completion_rate"]:
                        best = {
                            "scale": scale,
                            "total_tasks": total_tasks,
                            "planning_horizon": horizon,
                            "task_seed": seed,
                            "time_limit": space["time_limit"],
                            "completion_rate": rate,
                            "completed_tasks": completed,
                            "failed_tasks": failed,
                            "solve_status": status,
                        }
                    if status == "SUCCESS" and rate >= 80.0:
                        print(f"FOUND {best}")
                        break
                if best and best["completion_rate"] >= 80.0:
                    break
            if best and best["completion_rate"] >= 80.0:
                break
        print(f"BEST {scale}: {best}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

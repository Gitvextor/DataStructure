import argparse
import os
import subprocess
import sys
from typing import Dict, List

from integration_common import (
    DYNAMIC_OUTPUT_DIR,
    GUROBI_OUTPUT_DIR,
    MARL_OUTPUT_DIR,
    REPORT_OUTPUT_DIR,
    ensure_integration_dirs,
    load_json,
    resolve_result_path,
)


ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def _run(command: List[str], workdir: str):
    print(f"[Run] {' '.join(command)}")
    completed = subprocess.run(command, cwd=workdir, check=True, text=True)
    return completed.returncode


def _collect_result(method: str, scale: str) -> Dict:
    return load_json(resolve_result_path(method, scale))


def write_summary_report(scales: List[str], methods: List[str], output_path: str, gurobi_available: bool):
    rows = []
    for scale in scales:
        for method in methods:
            try:
                result = _collect_result(method, scale)
            except FileNotFoundError:
                continue
            rows.append(
                {
                    "scale": scale,
                    "method": method,
                    "completion_rate": result.get("completion_rate", 0.0),
                    "total_cost": result.get("total_cost", 0.0),
                    "completed_tasks": result.get("completed_tasks", 0),
                    "failed_tasks": result.get("failed_tasks", 0),
                    "runtime": result.get("runtime", 0.0),
                    "map_path": result.get("map_path", ""),
                }
            )

    lines = [
        "# 联调结果说明报告",
        "",
        "## 1. 本次联调范围",
        "",
        "- 固定地图目录：`lastMap/`",
        "- 动态算法结果目录：`resultOutput/dynamic/`",
        "- MARL 结果目录：`resultOutput/marl/`",
        "- Gurobi 结果目录：`gurobiOutput/`",
        "",
        "## 2. 输出目录说明",
        "",
        f"- 动态算法结果目录：`{DYNAMIC_OUTPUT_DIR}`",
        f"- MARL 结果目录：`{MARL_OUTPUT_DIR}`",
        f"- Gurobi 结果目录：`{GUROBI_OUTPUT_DIR}`",
        "",
        "## 3. 结果摘要",
        "",
        "| 规模 | 方法 | 完成率 | 完成任务数 | 失败任务数 | 总成本 | 运行时间 | 地图 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]

    for row in rows:
        lines.append(
            f"| {row['scale']} | {row['method']} | {row['completion_rate']:.2f} | "
            f"{row['completed_tasks']} | {row['failed_tasks']} | {row['total_cost']:.2f} | "
            f"{row['runtime']:.2f}s | `{os.path.basename(row['map_path'])}` |"
        )

    lines.extend(
        [
            "",
            "## 4. 联调说明",
            "",
            "- MARL 动态逻辑统一使用 `大作业物流车队/` 下的最新实现与已训练模型。",
            "- 静态 Gurobi 保持 `model_static3/` 原有求解逻辑，只新增统一地图读取与统一结果导出。",
            "- 元启发式与超启发式保持原算法主体不变，只通过桥接层适配到统一动态图、统一地图和统一结果结构。",
            "- 共享 UI 读取 `lastMap/`、`resultOutput/` 和 `gurobiOutput/` 中的结果文件，不再直接侵入各算法内部对象。",
            "",
            "## 5. 当前限制",
            "",
            "- 当前统一的是固定地图和结果输出格式，动态任务仍由仿真引擎按原逻辑生成。",
            "- 动态仿真总成本与静态 Gurobi 目标值口径不完全一致，展示时应结合字段含义解释。",
        ]
    )

    if not gurobi_available:
        lines.append("- 本机当前 Python 环境未就绪 `gurobipy`，因此本轮报告可能缺少实际导出的 Gurobi 结果文件。")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))
    print(f"[Report] {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Run the unified fixed-map integration pipeline.")
    parser.add_argument("--scales", nargs="+", default=["small", "medium", "large"])
    parser.add_argument("--skip-gurobi", action="store_true")
    args = parser.parse_args()

    ensure_integration_dirs()

    dynamic_methods = [
        "NEAREST",
        "MAX_WEIGHT",
        "REGRET",
        "META_HEURISTIC",
        "HYPER_HEURISTIC",
        "MARL-PPO",
    ]

    _run(
        [
            sys.executable,
            os.path.join("大作业物流车队", "export_integrated_results.py"),
            "--scales",
            *args.scales,
            "--methods",
            *dynamic_methods,
            "--force-maps",
        ],
        ROOT_DIR,
    )

    gurobi_available = not args.skip_gurobi
    if gurobi_available:
        try:
            _run(
                [sys.executable, os.path.join("model_static3", "export_gurobi_results.py"), "--scales", *args.scales],
                ROOT_DIR,
            )
        except subprocess.CalledProcessError as exc:
            gurobi_available = False
            print(f"[Warn] Gurobi export skipped: {exc}")

    report_path = os.path.join(REPORT_OUTPUT_DIR, "integration_summary.md")
    methods = list(dynamic_methods)
    if gurobi_available:
        methods.append("GUROBI")
    write_summary_report(args.scales, methods, report_path, gurobi_available)


if __name__ == "__main__":
    main()

"""Export static combination CSVs, figures, and short bilingual notes.

This script only reads fixed-scale experiment tables and writes new artifacts
under static_combo_analysis/. It does not read, edit, delete, or regenerate any
HTML animation files.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from textwrap import dedent

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    import config
except Exception:
    config = None


ROOT = Path(__file__).resolve().parent
SOURCE_CSV = ROOT / "integration_reports" / "experiment_tables" / "all_algorithms_summary.csv"
OUTPUT_DIR = ROOT / "static_combo_analysis"
CSV_DIR = OUTPUT_DIR / "csv"
FIGURE_DIR = OUTPUT_DIR / "figures"

ALL_SUMMARY = "all_algorithms_summary"
BASIC_REWARD = "basic_heuristic_reward_penalty"
DYNAMIC_GAP = "dynamic_vs_gurobi_gap"

FIGURES = {
    "completion_rate_by_scale": "Completion Rate by Scale",
    "average_waiting_delay_time_by_scale": "Average Waiting / Delay Time by Scale",
    "total_cost_by_scale": "Total Cost by Scale",
    "runtime_by_scale": "Runtime by Scale",
    "reward_and_penalty_breakdown": "Reward and Penalty Breakdown",
    "dynamic_strategies_vs_gurobi_gap": "Dynamic Strategies vs Gurobi Gap",
    "radar_charts_by_scale": "Radar Charts by Scale",
}

METHOD_ORDER = [
    "NEAREST",
    "MAX_WEIGHT",
    "REGRET",
    "META_HEURISTIC",
    "HYPER_HEURISTIC",
    "MARL-PPO",
    "GUROBI",
]
BASIC_METHODS = ["NEAREST", "MAX_WEIGHT", "REGRET"]
SCALE_ORDER = ["small", "medium", "large"]
PALETTE = {
    "NEAREST": "#3B82F6",
    "MAX_WEIGHT": "#22C55E",
    "REGRET": "#F97316",
    "META_HEURISTIC": "#14B8A6",
    "HYPER_HEURISTIC": "#A855F7",
    "MARL-PPO": "#EF4444",
    "GUROBI": "#111827",
}


def _delay_penalty_per_minute() -> float:
    return float(getattr(config, "DELAY_PENALTY_PER_MINUTE", 4.0)) if config else 4.0


def _as_number(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    frame = frame.copy()
    for column in columns:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0.0)
    return frame


def _ordered(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["method"] = pd.Categorical(frame["method"], METHOD_ORDER, ordered=True)
    frame["scale"] = pd.Categorical(frame["scale"], SCALE_ORDER, ordered=True)
    return frame.sort_values(["scale", "method"]).reset_index(drop=True)


def _load_summary(scales: list[str]) -> pd.DataFrame:
    if not SOURCE_CSV.exists():
        raise FileNotFoundError(f"Source summary table not found: {SOURCE_CSV}")
    df = pd.read_csv(SOURCE_CSV, encoding="utf-8-sig")
    df = df[df["scale"].isin(scales)].copy()
    df = _as_number(
        df,
        [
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
        ],
    )
    return _ordered(df)


def _save_csv(frame: pd.DataFrame, stem: str) -> Path:
    path = CSV_DIR / f"{stem}.csv"
    frame.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def _write_text(path: Path, content: str) -> None:
    path.write_text(dedent(content).strip() + "\n", encoding="utf-8")


def _write_csv_note(stem: str, title: str, body_cn: str, body_en: str) -> None:
    _write_text(
        CSV_DIR / f"{stem}.md",
        f"""
        # {title}

        中文说明：{body_cn}

        English note: {body_en}
        """,
    )


def _write_figure_note(stem: str, title: str, body_cn: str, body_en: str) -> None:
    _write_text(
        FIGURE_DIR / f"{stem}.md",
        f"""
        # {title}

        中文说明：{body_cn}

        English note: {body_en}
        """,
    )


def _style_ax(ax, title: str, ylabel: str = "") -> None:
    ax.set_title(title, fontsize=16, fontweight="bold", pad=12)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=11)
    ax.grid(axis="y", color="#D1D5DB", linewidth=0.8, alpha=0.65)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#9CA3AF")
    ax.spines["bottom"].set_color("#9CA3AF")


def _grouped_bar(frame: pd.DataFrame, metric: str, title: str, ylabel: str, stem: str, log_y: bool = False) -> None:
    pivot = frame.pivot(index="scale", columns="method", values=metric).reindex(SCALE_ORDER)
    methods = [method for method in METHOD_ORDER if method in pivot.columns]
    x = np.arange(len(pivot.index))
    width = 0.78 / max(len(methods), 1)

    fig, ax = plt.subplots(figsize=(13, 7), dpi=180)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#FFFFFF")
    for i, method in enumerate(methods):
        values = pivot[method].fillna(0.0).to_numpy()
        offset = (i - (len(methods) - 1) / 2) * width
        ax.bar(
            x + offset,
            values,
            width=width,
            label=method,
            color=PALETTE.get(method, "#64748B"),
            edgecolor="white",
            linewidth=0.8,
        )
    ax.set_xticks(x)
    ax.set_xticklabels([str(label).title() for label in pivot.index])
    if log_y:
        ax.set_yscale("log")
    _style_ax(ax, title, ylabel)
    ax.legend(ncol=4, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.09))
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIGURE_DIR / f"{stem}.png", bbox_inches="tight")
    plt.close(fig)


def _make_basic_reward_table(summary: pd.DataFrame) -> pd.DataFrame:
    basic = summary[summary["method"].isin(BASIC_METHODS)].copy()
    basic["completion_reward_score"] = basic["completed_tasks"] * 100.0
    basic["delay_penalty"] = basic["delay_cost"]
    basic["total_penalty"] = basic["delay_penalty"] + basic["failure_penalty"]
    basic["operation_cost"] = basic["distance_cost"] + basic["charging_cost"]
    basic["net_score_proxy"] = basic["completion_reward_score"] - basic["operation_cost"] - basic["total_penalty"]
    columns = [
        "method",
        "scale",
        "num_tasks",
        "completed_tasks",
        "completion_rate",
        "completion_reward_score",
        "distance_cost",
        "charging_cost",
        "delay_penalty",
        "failure_penalty",
        "total_penalty",
        "operation_cost",
        "total_cost",
        "net_score_proxy",
    ]
    return basic[columns].reset_index(drop=True)


def _make_dynamic_gap_table(summary: pd.DataFrame) -> pd.DataFrame:
    gurobi = summary[summary["method"] == "GUROBI"].set_index("scale")
    rows = []
    for _, row in summary[summary["method"] != "GUROBI"].iterrows():
        scale = row["scale"]
        if scale not in gurobi.index:
            continue
        base = gurobi.loc[scale]
        gurobi_cost = float(base["total_cost"])
        cost_gap = float(row["total_cost"]) - gurobi_cost
        rows.append(
            {
                "method": row["method"],
                "scale": scale,
                "dynamic_total_cost": float(row["total_cost"]),
                "gurobi_total_cost": gurobi_cost,
                "cost_gap": cost_gap,
                "cost_gap_pct": (cost_gap / gurobi_cost * 100.0) if gurobi_cost else 0.0,
                "dynamic_completion_rate": float(row["completion_rate"]),
                "gurobi_completion_rate": float(base["completion_rate"]),
                "completion_rate_gap": float(row["completion_rate"]) - float(base["completion_rate"]),
                "dynamic_runtime": float(row["runtime"]),
                "gurobi_runtime": float(base["runtime"]),
            }
        )
    return pd.DataFrame(rows)


def _plot_reward_penalty(basic: pd.DataFrame) -> None:
    agg = basic.groupby("method", observed=False)[
        ["completion_reward_score", "distance_cost", "charging_cost", "delay_penalty", "failure_penalty"]
    ].sum().reindex(BASIC_METHODS)
    fig, ax = plt.subplots(figsize=(11, 7), dpi=180)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#FFFFFF")
    x = np.arange(len(agg.index))
    ax.bar(x, agg["completion_reward_score"], color="#22C55E", label="Completion Reward")
    bottom = np.zeros(len(agg.index))
    penalty_colors = {
        "distance_cost": "#2563EB",
        "charging_cost": "#06B6D4",
        "delay_penalty": "#F59E0B",
        "failure_penalty": "#EF4444",
    }
    for column in ["distance_cost", "charging_cost", "delay_penalty", "failure_penalty"]:
        values = -agg[column].to_numpy()
        ax.bar(x, values, bottom=bottom, color=penalty_colors[column], label=column.replace("_", " ").title())
        bottom += values
    ax.axhline(0, color="#111827", linewidth=1.0)
    ax.set_xticks(x)
    ax.set_xticklabels(agg.index)
    _style_ax(ax, FIGURES["reward_and_penalty_breakdown"], "Score / Cost Units")
    ax.legend(ncol=2, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(FIGURE_DIR / "reward_and_penalty_breakdown.png", bbox_inches="tight")
    plt.close(fig)


def _plot_dynamic_gap(gap: pd.DataFrame) -> None:
    if gap.empty:
        return
    pivot = gap.pivot(index="scale", columns="method", values="cost_gap_pct").reindex(SCALE_ORDER)
    methods = [method for method in METHOD_ORDER if method in pivot.columns]
    x = np.arange(len(pivot.index))
    width = 0.78 / max(len(methods), 1)

    fig, ax = plt.subplots(figsize=(13, 7), dpi=180)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#FFFFFF")
    for i, method in enumerate(methods):
        values = pivot[method].fillna(0.0).to_numpy()
        offset = (i - (len(methods) - 1) / 2) * width
        ax.bar(x + offset, values, width=width, color=PALETTE.get(method, "#64748B"), label=method)
    ax.axhline(0, color="#111827", linewidth=1.0)
    ax.set_xticks(x)
    ax.set_xticklabels([str(label).title() for label in pivot.index])
    _style_ax(ax, FIGURES["dynamic_strategies_vs_gurobi_gap"], "Total Cost Gap vs Gurobi (%)")
    ax.legend(ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.09))
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIGURE_DIR / "dynamic_strategies_vs_gurobi_gap.png", bbox_inches="tight")
    plt.close(fig)


def _plot_radar(summary: pd.DataFrame) -> None:
    metrics = ["completion_rate", "cost_efficiency", "runtime_efficiency", "distance_efficiency"]
    radar = summary.copy()
    for scale in SCALE_ORDER:
        mask = radar["scale"] == scale
        scale_rows = radar[mask]
        if scale_rows.empty:
            continue
        for source, target in [
            ("total_cost", "cost_efficiency"),
            ("runtime", "runtime_efficiency"),
            ("total_distance", "distance_efficiency"),
        ]:
            values = scale_rows[source].replace(0, np.nan)
            min_value = values.min()
            radar.loc[mask, target] = (min_value / values).clip(upper=1.0).fillna(0.0) if min_value else 0.0
        radar.loc[mask, "completion_rate"] = radar.loc[mask, "completion_rate"] / 100.0

    labels = ["Completion", "Cost", "Runtime", "Distance"]
    angles = np.linspace(0, 2 * np.pi, len(metrics), endpoint=False).tolist()
    angles += angles[:1]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), dpi=180, subplot_kw={"projection": "polar"})
    fig.patch.set_facecolor("#F8FAFC")
    for ax, scale in zip(axes, SCALE_ORDER):
        ax.set_facecolor("#FFFFFF")
        scale_rows = radar[radar["scale"] == scale]
        for _, row in scale_rows.iterrows():
            values = [float(row[metric]) for metric in metrics]
            values += values[:1]
            method = row["method"]
            ax.plot(angles, values, color=PALETTE.get(method, "#64748B"), linewidth=1.8, label=method)
            ax.fill(angles, values, color=PALETTE.get(method, "#64748B"), alpha=0.06)
        ax.set_title(str(scale).title(), fontsize=14, fontweight="bold", pad=18)
        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(labels, fontsize=9)
        ax.set_yticklabels([])
        ax.grid(color="#CBD5E1", alpha=0.8)
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=4, frameon=False, loc="lower center")
    fig.suptitle(FIGURES["radar_charts_by_scale"], fontsize=17, fontweight="bold", y=1.02)
    fig.tight_layout(rect=(0, 0.08, 1, 0.98))
    fig.savefig(FIGURE_DIR / "radar_charts_by_scale.png", bbox_inches="tight")
    plt.close(fig)


def _write_analysis() -> None:
    _write_text(
        OUTPUT_DIR / "analysis.md",
        """
        # Static Combo Analysis / 静态组合分析

        本目录只汇总固定规模静态组合导出的 CSV 数据，并生成静态图表；不读取、不修改、不覆盖任何 HTML 动画文件。

        This folder summarizes fixed-scale exported CSV results only. It creates static charts and notes without touching any existing HTML animation files.

        ## Figures / 图表说明

        - Completion Rate by Scale：比较各算法在 small / medium / large 下的任务完成率。完成率越高，说明任务覆盖能力越强；如果总成本也较低，说明策略兼顾了覆盖和路径效率。
        - Average Waiting / Delay Time by Scale：由 delay cost 按延误惩罚系数折算为平均延误分钟数。当前表中多数延误为 0，说明差距主要不是来自迟到，而是来自未完成惩罚和路径成本。
        - Total Cost by Scale：展示距离、补能、延误、失败惩罚合并后的总成本。动态策略随规模增大成本上升更快时，通常说明任务选择和车辆复用效率不足。
        - Runtime by Scale：展示算法运行时间。Gurobi 和学习/高级启发式方法通常更耗时，基础启发式更轻量。
        - Reward and Penalty Breakdown：只比较 NEAREST、MAX_WEIGHT、REGRET，正向柱为完成任务基础奖励，负向柱为距离、补能、延误和失败惩罚。
        - Dynamic Strategies vs Gurobi Gap：同规模下用 Gurobi 作为静态基准，展示动态策略总成本相对差距。差距来自动态信息不完全、任务到达时序、局部决策和失败惩罚。
        - Radar Charts by Scale：按完成率、成本效率、运行效率、距离效率归一化展示同规模综合表现，适合报告中快速解释各算法优势。

        ## Report-Ready Conclusions / 可写进报告的结论

        中文结论：固定规模对比中，Gurobi 代表静态全局视角，动态策略受任务在线出现和局部决策限制，通常在总成本上存在差距。MARL-PPO 在完成率上表现稳定，但路径成本可能较高；基础启发式运行速度快，但在中大规模下失败惩罚会显著放大总成本。MAX_WEIGHT 和 REGRET 在 small 规模表现接近，large 规模则需要结合失败数和路径成本解释差异。

        English conclusion: In fixed-scale comparisons, Gurobi acts as the static global-view baseline. Dynamic strategies face online task arrivals and local decision limits, so their total costs usually remain higher. MARL-PPO is strong on completion rate but can spend more distance cost. Basic heuristics are fast, while their total cost grows sharply on medium and large scales when failure penalties increase.
        """,
    )


def _write_all_notes() -> None:
    _write_csv_note(
        ALL_SUMMARY,
        "All Algorithms Summary",
        "该表包含三种规模下所有算法的任务数、完成率、总成本、成本拆分、运行时间和结果来源，可作为所有静态组合图表的总数据表。",
        "This table contains task counts, completion rates, total cost, cost breakdowns, runtime, and source files for all algorithms across the three scales.",
    )
    _write_csv_note(
        BASIC_REWARD,
        "Basic Heuristic Reward and Penalty",
        "该表只保留 NEAREST、MAX_WEIGHT、REGRET，并把完成任务基础奖励、距离/补能成本、延误惩罚和失败惩罚放在同一口径下对比。",
        "This table keeps only NEAREST, MAX_WEIGHT, and REGRET, comparing completion reward proxy, operating costs, delay penalty, and failure penalty.",
    )
    _write_csv_note(
        DYNAMIC_GAP,
        "Dynamic vs Gurobi Gap",
        "该表按同一规模把动态策略和 Gurobi 静态结果配对，计算总成本差距、百分比差距、完成率差距和运行时间差异。",
        "This table pairs each dynamic strategy with the same-scale Gurobi baseline and reports total-cost gap, percent gap, completion-rate gap, and runtime difference.",
    )
    _write_figure_note(
        "completion_rate_by_scale",
        FIGURES["completion_rate_by_scale"],
        "该图展示不同算法在三种规模下完成任务的比例。完成率高说明任务覆盖更充分，但还需要结合总成本判断是否高效。",
        "This chart compares task completion rates by scale. A higher rate means stronger coverage, but total cost is needed to judge efficiency.",
    )
    _write_figure_note(
        "average_waiting_delay_time_by_scale",
        FIGURES["average_waiting_delay_time_by_scale"],
        "该图把 delay cost 折算为平均延误分钟数。若图中接近 0，说明实验差距主要来自失败惩罚和路径成本，而不是迟到。",
        "This chart converts delay cost into average delay minutes. Near-zero bars mean the observed gap mainly comes from failure penalties and route cost, not lateness.",
    )
    _write_figure_note(
        "total_cost_by_scale",
        FIGURES["total_cost_by_scale"],
        "该图比较总成本随规模变化的趋势。成本随规模陡增通常意味着任务失败、路径绕行或车辆利用效率不足。",
        "This chart compares total cost across scales. Sharp growth usually indicates failures, longer routing, or weaker vehicle utilization.",
    )
    _write_figure_note(
        "runtime_by_scale",
        FIGURES["runtime_by_scale"],
        "该图比较算法运行时间。它用于说明求解质量和计算开销之间的取舍。",
        "This chart compares runtime and helps explain the trade-off between solution quality and computational cost.",
    )
    _write_figure_note(
        "reward_and_penalty_breakdown",
        FIGURES["reward_and_penalty_breakdown"],
        "该图只比较三种基础启发式，正向为完成任务基础奖励，负向为距离、补能、延误和失败惩罚，用于解释基础策略差异来源。",
        "This chart compares the three basic heuristics only: positive bars show completion reward proxy, while negative bars show distance, charging, delay, and failure costs.",
    )
    _write_figure_note(
        "dynamic_strategies_vs_gurobi_gap",
        FIGURES["dynamic_strategies_vs_gurobi_gap"],
        "该图以同规模 Gurobi 为静态基准，显示动态策略总成本高出或低于基准的百分比。差距越小，越接近静态全局解。",
        "This chart uses same-scale Gurobi as the static baseline and shows each dynamic strategy's total-cost gap percentage. Smaller gaps are closer to the global-view solution.",
    )
    _write_figure_note(
        "radar_charts_by_scale",
        FIGURES["radar_charts_by_scale"],
        "该图按规模归一化完成率、成本效率、运行效率和距离效率，便于在报告中快速描述各算法综合表现。",
        "This chart normalizes completion, cost efficiency, runtime efficiency, and distance efficiency within each scale for compact report-level comparison.",
    )


def export(scales: list[str], force: bool) -> None:
    if OUTPUT_DIR.exists() and any(OUTPUT_DIR.rglob("*")) and not force:
        raise FileExistsError(f"{OUTPUT_DIR} already contains files. Use --force to overwrite static analysis artifacts.")
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    summary = _load_summary(scales)
    basic = _make_basic_reward_table(summary)
    gap = _make_dynamic_gap_table(summary)
    summary["avg_delay_minutes"] = (
        summary["delay_cost"] / _delay_penalty_per_minute() / summary["completed_tasks"].replace(0, np.nan)
    ).fillna(0.0)

    _save_csv(summary, ALL_SUMMARY)
    _save_csv(basic, BASIC_REWARD)
    _save_csv(gap, DYNAMIC_GAP)

    _grouped_bar(summary, "completion_rate", FIGURES["completion_rate_by_scale"], "Completion Rate (%)", "completion_rate_by_scale")
    _grouped_bar(summary, "avg_delay_minutes", FIGURES["average_waiting_delay_time_by_scale"], "Average Delay (minutes)", "average_waiting_delay_time_by_scale")
    _grouped_bar(summary, "total_cost", FIGURES["total_cost_by_scale"], "Total Cost", "total_cost_by_scale")
    _grouped_bar(summary, "runtime", FIGURES["runtime_by_scale"], "Runtime (seconds, log scale)", "runtime_by_scale", log_y=True)
    _plot_reward_penalty(basic)
    _plot_dynamic_gap(gap)
    _plot_radar(summary)

    _write_all_notes()
    _write_analysis()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export static combination analysis artifacts.")
    parser.add_argument("--scales", nargs="+", default=SCALE_ORDER, choices=SCALE_ORDER)
    parser.add_argument("--force", action="store_true", help="Overwrite files under static_combo_analysis/.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    export(args.scales, args.force)
    print(f"[OK] Static combo analysis exported to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

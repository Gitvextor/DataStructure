import math
from typing import Dict, Optional

import matplotlib.pyplot as plt

from integration_common import load_json, resolve_result_path

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def load_method_result(method: str, scale: str) -> Dict:
    return load_json(resolve_result_path(method, scale))


def _load_map(map_path: str) -> Dict:
    return load_json(map_path)


def plot_map_result(result: Dict, title: Optional[str] = None):
    map_data = _load_map(result["map_path"])
    fig, ax = plt.subplots(figsize=(10, 8))
    fig.patch.set_facecolor("#092B42")
    ax.set_facecolor("#0e2433")

    for edge in map_data.get("edges", []):
        u = str(edge["u"])
        v = str(edge["v"])
        pos_u = map_data["node_positions"][u]
        pos_v = map_data["node_positions"][v]
        ax.plot(
            [pos_u[0], pos_v[0]],
            [pos_u[1], pos_v[1]],
            color="#35556b",
            linewidth=1.0,
            alpha=0.24,
            zorder=1,
        )

    for node_id, pos in map_data.get("node_positions", {}).items():
        attrs = map_data.get("nodes", {}).get(node_id, {})
        node_type = attrs.get("node_type", "road")
        if int(node_id) == int(map_data.get("depot_id", 0)):
            ax.scatter(pos[0], pos[1], c="#FDB338", s=220, marker="s", edgecolors="white", linewidths=1.6, zorder=5)
        elif node_type == "station":
            ax.scatter(pos[0], pos[1], c="#00D2FF", s=92, marker="^", edgecolors="white", linewidths=1.1, zorder=4)
        else:
            ax.scatter(pos[0], pos[1], c="#9fb9c9", s=14, alpha=0.55, zorder=2)

    palette = ["#FDB338", "#00D2FF", "#FF7F50", "#7BD389", "#FF5C8A", "#C9A0FF", "#56CFE1", "#FFD166"]
    for idx, (_, route) in enumerate(sorted(result.get("vehicle_routes", {}).items(), key=lambda item: int(item[0]))):
        if len(route) < 2:
            continue

        xs = []
        ys = []
        for node in route:
            pos = map_data["node_positions"].get(str(node))
            if pos is None:
                continue
            xs.append(pos[0])
            ys.append(pos[1])

        if len(xs) >= 2:
            color = palette[idx % len(palette)]
            ax.plot(xs, ys, linewidth=5.8, color=color, alpha=0.10, zorder=5)
            ax.plot(xs, ys, linewidth=3.0, color=color, alpha=0.92, zorder=6)

    ax.tick_params(colors="white")
    ax.grid(color="#35556b", alpha=0.18)
    ax.set_aspect("equal")
    ax.set_title(title or f"{result['method']} | {result['scale']}", color="white", fontsize=15, pad=16, fontweight="bold")
    plt.tight_layout()
    return fig


def _safe_value(value):
    if value is None:
        return 0.0
    return float(value)


def plot_result_dashboard(main_result: Dict, comparison_result: Optional[Dict] = None, title: str = "全息态势感知中心 - 决策剖析大屏"):
    fig = plt.figure(figsize=(14, 6), facecolor="#092B42")
    ax_radar = fig.add_subplot(1, 2, 1, projection="polar")
    ax_donut = fig.add_subplot(1, 2, 2)

    radar_metrics = [
        ("completion_rate", True, "完成率"),
        ("total_cost", False, "总成本"),
        ("failed_tasks", False, "失败任务"),
        ("total_distance", False, "总距离"),
        ("charging_cost", False, "充电成本"),
        ("runtime", False, "运行时间"),
    ]
    labels = [label for _, _, label in radar_metrics]

    def normalize_values(result_a: Dict, result_b: Optional[Dict]):
        rows_a = []
        rows_b = []
        for key, higher_is_better, _ in radar_metrics:
            a = _safe_value(result_a.get(key, 0.0))
            b = _safe_value(result_b.get(key, 0.0)) if result_b else a
            max_v = max(a, b, 1e-6)
            min_v = min(a, b)
            if math.isclose(max_v, min_v):
                na = nb = 1.0
            else:
                na = (a - min_v) / (max_v - min_v)
                nb = (b - min_v) / (max_v - min_v)
            if not higher_is_better:
                na = 1.0 - na
                nb = 1.0 - nb
            rows_a.append(na)
            rows_b.append(nb)
        rows_a.append(rows_a[0])
        rows_b.append(rows_b[0])
        return rows_a, rows_b

    main_norm, comp_norm = normalize_values(main_result, comparison_result)
    angles = [n / float(len(labels)) * 2 * math.pi for n in range(len(labels))]
    angles.append(angles[0])

    ax_radar.set_facecolor("#092B42")
    ax_radar.plot(angles, main_norm, color="#00D2FF", linewidth=2.5, label=main_result["method"])
    ax_radar.fill(angles, main_norm, color="#00D2FF", alpha=0.16)
    if comparison_result:
        ax_radar.plot(
            angles,
            comp_norm,
            color="#FDB338",
            linewidth=4,
            linestyle="--",
            alpha=0.6,
            label=comparison_result["method"],
        )
        ax_radar.fill(angles, comp_norm, color="#FDB338", alpha=0.05)
    ax_radar.set_theta_offset(math.pi / 2)
    ax_radar.set_theta_direction(-1)
    ax_radar.set_xticks(angles[:-1])
    ax_radar.set_xticklabels(labels, color="#8A9BA8")
    ax_radar.set_yticklabels([])
    ax_radar.grid(color="#105186", alpha=0.45, linewidth=0.6)
    ax_radar.spines["polar"].set_color("#105186")
    ax_radar.set_title(title, color="white", pad=24, fontsize=15, fontweight="bold")
    ax_radar.legend(
        loc="upper right",
        bbox_to_anchor=(1.15, 1.15),
        facecolor="#171C1D",
        edgecolor="#105186",
        labelcolor="white",
    )

    ax_donut.set_facecolor("#092B42")
    cost_components = {
        "行驶磨损": _safe_value(main_result.get("distance_cost", 0.0)),
        "充电费用": _safe_value(main_result.get("charging_cost", 0.0)),
        "惩罚成本": _safe_value(main_result.get("delay_cost", 0.0))
        + _safe_value(main_result.get("delay_penalty", 0.0))
        + _safe_value(main_result.get("failure_penalty", 0.0)),
    }
    cost_components = {name: value for name, value in cost_components.items() if value > 0}

    if cost_components:
        wedges, texts, autotexts = ax_donut.pie(
            list(cost_components.values()),
            labels=list(cost_components.keys()),
            colors=["#00B0FF", "#00E676", "#FF5252"][: len(cost_components)],
            explode=[0.03] * len(cost_components),
            autopct="%1.1f%%",
            startangle=140,
            pctdistance=0.75,
            textprops=dict(color="#8A9BA8", fontweight="bold", fontsize=11),
            wedgeprops=dict(width=0.25, edgecolor="#092B42", linewidth=1.5),
        )
        for autotext in autotexts:
            autotext.set_color("white")
            autotext.set_fontsize(10)
            autotext.set_fontweight("bold")

        ax_donut.text(0, 0.1, "TOTAL COST", ha="center", va="center", color="#8A9BA8", fontsize=12, fontweight="bold")
        ax_donut.text(
            0,
            -0.15,
            f"{_safe_value(main_result.get('total_cost', 0.0)):.1f}",
            ha="center",
            va="center",
            color="#FDB338",
            fontsize=22,
            fontweight="bold",
        )
        ax_donut.set_title("主策略全域成本沙盘", color="white", pad=24, fontsize=15, fontweight="bold")
    else:
        ax_donut.text(0.5, 0.5, "暂无成本数据", ha="center", va="center", color="white")

    fig.tight_layout()
    return fig

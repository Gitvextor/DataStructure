"""
plotter.py - Advanced Visualization tools for simulation results with UI integration
"""
import os
from typing import List, Dict, Optional
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.offsetbox import OffsetImage, AnnotationBbox
import matplotlib.image as mpimg

from models.graph import CityGraph
from models.vehicle import Vehicle
from models.task import Task, TaskStatus
from models.station import ChargingStation
import config
from visualization.display_coords import DisplayCoordinateProjector

class SimulationPlotter:
    """Advanced Visualization tools for EV fleet scheduling simulation."""

    def __init__(self, figsize: tuple = (12, 8)):
        """Initialize plotter with default figure size."""
        self.figsize = figsize
        self.figs = []
        # 采用高对比度的现代风格，更适合作为UI软件嵌入
        try:
            plt.style.use('seaborn-v0_8-darkgrid')
        except:
            plt.style.use('ggplot')

    def _add_custom_icon(self, ax, image_path, x, y, zoom=0.1, fallback_marker='o', fallback_color='red', fallback_size=100, zorder=5):
        """
        核心渲染贴图引擎：支持加载 jpg/png 图标。
        如果图片路径不存在或加载失败，自动降级为原生散点图形，防止程序崩溃。
        """
        if image_path and os.path.exists(image_path):
            try:
                img = mpimg.imread(image_path)
                imagebox = OffsetImage(img, zoom=zoom)
                ab = AnnotationBbox(imagebox, (x, y), frameon=False, zorder=zorder)
                ax.add_artist(ab)
                return True
            except Exception as e:
                print(f"Warning: 无法加载图片 {image_path}, 将使用默认形状代替。错误: {e}")

        # 降级方案：使用基础形状
        ax.scatter(x, y, marker=fallback_marker, c=fallback_color, s=fallback_size, edgecolors='white', zorder=zorder)
        return False

    def _draw_task_status_points(self, ax, task_rows=None, tasks=None, pos=None, display_projector=None, zorder=5):
        """Draw completed and failed task coordinates on topology maps."""
        pos = pos or {}
        display_projector = display_projector or DisplayCoordinateProjector(pos, [])
        rows = []

        for task in task_rows or []:
            status = str(task.get("status", "")).upper()
            if status not in {"COMPLETED", "FAILED", "TIMEOUT", "TIMED_OUT", "DEAD"}:
                continue

            coords = task.get("location_coords")
            node_id = task.get("location_node")
            if coords and len(coords) >= 2:
                task_x, task_y = float(coords[0]), float(coords[1])
            elif node_id is not None:
                try:
                    node_key = int(node_id)
                except Exception:
                    node_key = node_id
                if node_key not in pos:
                    continue
                task_x, task_y = pos[node_key]
            else:
                continue
            rows.append((status, task_x, task_y, task.get("task_id", node_id)))

        for task in tasks or []:
            if getattr(task, "parent_id", None) is not None:
                continue
            status_obj = getattr(task, "status", "")
            status = getattr(status_obj, "value", str(status_obj)).upper()
            if status not in {"COMPLETED", "FAILED", "TIMEOUT", "TIMED_OUT", "DEAD"}:
                continue

            node_id = getattr(task, "location_node", None)
            if node_id in pos:
                task_x, task_y = pos[node_id]
            elif getattr(task, "x", None) is not None and getattr(task, "y", None) is not None:
                task_x, task_y = float(task.x), float(task.y)
            else:
                continue
            rows.append((status, task_x, task_y, getattr(task, "id", node_id)))

        completed = []
        failed = []
        for status, task_x, task_y, task_id in rows:
            display_x, display_y = display_projector.snap_task_to_roadside(task_x, task_y, task_id)
            if status == "COMPLETED":
                completed.append((display_x, display_y))
            else:
                failed.append((display_x, display_y))

        if completed:
            xs, ys = zip(*completed)
            ax.scatter(xs, ys, marker='o', s=38, color="#00E676",
                       edgecolors="#171C1D", linewidths=0.8, alpha=0.86,
                       zorder=zorder, label="完成任务")
        if failed:
            xs, ys = zip(*failed)
            ax.scatter(xs, ys, marker='x', s=58, color="#FF3333",
                       linewidths=1.7, alpha=0.95,
                       zorder=zorder + 1, label="失败任务")

    def plot_city_map(self,
                      graph: CityGraph,
                      stations: Dict[int, ChargingStation],
                      tasks: List[Task] = None,
                      vehicles: List[Vehicle] = None,
                      title: str = "EV Fleet Dispatch Status",
                      save_path: str = None,
                      icons: Dict[str, str] = None):
        """
        绘制带有高级自定义图标的静态路网地图
        :param icons: 传入图片路径字典，例如: {'depot': 'warehouse.jpg', 'station': 'station.jpg', 'vehicle': 'truck.jpg'}
        """
        fig, ax = plt.subplots(figsize=self.figsize)
        icons = icons or {}

        # 优化坐标轴视觉
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        # 1. 渲染仓库 (Depot)
        depot_pos = graph.get_node_position(0)
        self._add_custom_icon(ax, icons.get('depot'), depot_pos[0], depot_pos[1],
                              zoom=0.15, fallback_marker='s', fallback_color='#e74c3c', fallback_size=250, zorder=6)

        # 2. 渲染充电站 (Charging Stations)
        for station_node in stations.keys():
            pos = graph.get_node_position(station_node)
            self._add_custom_icon(ax, icons.get('station'), pos[0], pos[1],
                                  zoom=0.02, fallback_marker='^', fallback_color='#2ecc71', fallback_size=150, zorder=4)

        # 3. 渲染动态任务点 (根据任务重量映射气泡大小)
        if tasks:
            pending = [t for t in tasks if t.status == TaskStatus.PENDING]
            completed = [t for t in tasks if t.status == TaskStatus.COMPLETED]
            failed = [t for t in tasks if t.status == TaskStatus.FAILED]

            if pending:
                sizes = [t.weight * 3 for t in pending]  # 根据载重动态调整气泡大小
                ax.scatter([t.x for t in pending], [t.y for t in pending],
                          c='#3498db', s=sizes, marker='o', alpha=0.6, edgecolors='white', zorder=3, label='Pending Tasks')
            if completed:
                ax.scatter([t.x for t in completed], [t.y for t in completed],
                          c='#95a5a6', s=50, marker='o', alpha=0.4, zorder=2, label='Completed')
            if failed:
                ax.scatter([t.x for t in failed], [t.y for t in failed],
                          c='#e74c3c', s=80, marker='x', linewidths=2, zorder=3, label='Failed/Timeout')

        # 4. 渲染车辆实体
        if vehicles:
            for i, vehicle in enumerate(vehicles):
                pos = graph.get_node_position(vehicle.current_position)
                # 使用自定义货车图标，如果找不到就用彩色菱形代替
                has_icon = self._add_custom_icon(ax, icons.get('vehicle'), pos[0], pos[1],
                                                 zoom=0.08, fallback_marker='D', fallback_color='#f1c40f', fallback_size=120, zorder=7)

                # 兼容性获取电量：自动尝试不同的属性名，找不到就不显示电量
                batt = getattr(vehicle, 'current_battery', getattr(vehicle, 'battery', None))
                label_text = f'V{vehicle.id}\n⚡{batt:.0f}' if batt is not None else f'V{vehicle.id}'

                # 在车辆旁边悬浮显示 HUD 面板
                ax.annotate(label_text, pos,
                            textcoords="offset points", xytext=(10, -10), fontsize=9,
                            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="gray", alpha=0.8), zorder=8)

        ax.set_xlim(-2, graph.city_size + 2)
        ax.set_ylim(-2, graph.city_size + 2)
        ax.set_xlabel('Longitude (km)', fontweight='bold')
        ax.set_ylabel('Latitude (km)', fontweight='bold')
        ax.set_title(title, fontsize=14, fontweight='bold', pad=15)

        # 修复自定义图标无法自动生成图例的问题
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax.legend(loc='upper right', framealpha=0.9, shadow=True)
        ax.set_aspect('equal')
        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')

        return fig, ax

    def plot_vehicle_routes(self,
                            graph: CityGraph,
                            vehicles: List[Vehicle],
                            tasks: List[Task],
                            stations: Dict[int, ChargingStation],
                            title: str = "Vehicle Optimal Routing Paths",
                            save_path: str = None,
                            icons: Dict[str, str] = None):
        """绘制车辆的行驶轨迹线"""
        fig, ax = self.plot_city_map(graph, stations, tasks, vehicles, title, icons=icons)

        # 使用高级色卡区分不同车辆路线
        colors = plt.cm.Set2(np.linspace(0, 1, len(vehicles)))

        for i, vehicle in enumerate(vehicles):
            if hasattr(vehicle, 'route_history') and vehicle.route_history:
                route_positions = [graph.get_node_position(node) for node in vehicle.route_history]
                if len(route_positions) > 1:
                    xs, ys = zip(*route_positions)
                    # 添加平滑且带有透明度的轨迹连线
                    ax.plot(xs, ys, '-', color=colors[i], linewidth=3, alpha=0.7, zorder=1)
                    # 在路径节点上打上小圆点增强路径感
                    ax.scatter(xs, ys, color=colors[i], s=20, alpha=0.5, zorder=1)

                    # 为了图例显示手动添加 patch
                    ax.plot([], [], '-', color=colors[i], linewidth=3, label=f'Fleet {vehicle.id} Path')

        ax.legend(loc='lower left', framealpha=0.9, shadow=True, fontsize=8)

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')

        return fig, ax

    def _plot_performance_dashboard_legacy(self, main_result: Dict, baseline_results: List[Dict] = None, title: str = ""):
        """
        深海高定版 UI：1x2 双联数据大屏
        (优化了色彩饱和度、环形镂空比例、以及重合雷达线的视觉层级)
        """
        import matplotlib.pyplot as plt
        import numpy as np

        # 修复中文乱码
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        # 稍微拉宽一点比例，让界面更舒展
        fig = plt.figure(figsize=(14, 6))
        fig.patch.set_facecolor('#092B42')

        ax_radar = fig.add_subplot(121, polar=True)
        ax_radar.set_facecolor('#092B42')
        ax_pie = fig.add_subplot(122)
        ax_pie.set_facecolor('#092B42')

        # ==========================================
        # 模块 1：左侧多维雷达图 (高级赛博透视风)
        # ==========================================
        metric_specs = [
            ('total_cost', '综合总成本', lambda r: r.get('total_cost', 0)),
            ('distance_cost', '行驶磨损', lambda r: r.get('distance_cost', 0)),
            ('charging_cost', '补能花销', lambda r: r.get('charging_cost', 0)),
            ('delay_penalty', '延误罚款', lambda r: r.get('delay_penalty', 0)),
            ('failure_penalty', '未完成/死单罚款', lambda r: r.get('failure_penalty', 0)),
        ]
        labels = [item[1] for item in metric_specs]
        num_vars = len(labels)
        angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
        angles += angles[:1]

        all_results = [main_result]
        if baseline_results:
            all_results.extend(baseline_results)

        raw_rows = [[float(getter(res) or 0) for _, _, getter in metric_specs] for res in all_results]
        axis_max = [max(row[idx] for row in raw_rows) for idx in range(len(metric_specs))]

        # 调优色彩：主线用高亮青色，基准线用暗金/紫色。
        # 雷达图按每个指标独立归一化，避免 total_cost 这类综合项压扁其他维度。
        for i, res in enumerate(all_results):
            strategy_name = res.get('strategy', f'Baseline {i}')
            raw_values = raw_rows[i]
            values = [
                (value / axis_max[idx] * 100) if axis_max[idx] > 0 else 0
                for idx, value in enumerate(raw_values)
            ]
            values += values[:1]

            if i == 0:
                # 当前策略：细致、锐利的高亮青色
                ax_radar.plot(angles, values, color='#00D2FF', linewidth=2.5, linestyle='-',
                              label=f"当前运行: {strategy_name}", zorder=4)
                ax_radar.fill(angles, values, color='#00D2FF', alpha=0.15, zorder=3)
            else:
                # 对手策略：作为背景基准，使用较宽但透明度高的暗金色虚线
                baseline_label = (
                    "静态基准: GUROBI"
                    if "GUROBI" in str(strategy_name).upper()
                    else f"后台基准: {strategy_name}"
                )
                ax_radar.plot(angles, values, color='#FDB338', linewidth=4, linestyle='--',
                              label=baseline_label, alpha=0.6, zorder=2)
                ax_radar.fill(angles, values, color='#FDB338', alpha=0.05, zorder=1)

        ax_radar.set_theta_offset(np.pi / 2)
        ax_radar.set_theta_direction(-1)
        # 标签颜色调为低调的高级灰白
        ax_radar.set_thetagrids(np.degrees(angles[:-1]), labels, color='#8A9BA8', fontweight='bold', fontsize=12)
        ax_radar.set_yticklabels([])
        ax_radar.set_ylim(0, 100)

        # 网格线调得极暗，不抢戏
        ax_radar.grid(color='#105186', linestyle='-', linewidth=0.5, alpha=0.5)
        ax_radar.spines['polar'].set_color('#105186')

        # 图例框样式优化
        leg = ax_radar.legend(loc='upper right', bbox_to_anchor=(1.15, 1.15), facecolor='#171C1D', edgecolor='#105186',
                              labelcolor='#F0F2F3', fontsize=10)
        leg.get_frame().set_alpha(0.8)

        ax_radar.set_title("算法策略空间雷达矩阵", color='#F0F2F3', fontsize=15, fontweight='bold', pad=25)

        def fmt_value(value):
            return f"{float(value):.1f}"

        table_lines = []
        for idx, res in enumerate(all_results[:2]):
            prefix = "当前" if idx == 0 else "基准"
            raw = raw_rows[idx]
            table_lines.append(
                f"{prefix}: 总{fmt_value(raw[0])} | 距{fmt_value(raw[1])} | "
                f"补{fmt_value(raw[2])} | 延{fmt_value(raw[3])} | 未{fmt_value(raw[4])}"
            )
        ax_radar.text(
            0.5, -0.15,
            "\n".join(table_lines) + "\n雷达半径=同指标相对最大值，原始成本见上方数值",
            transform=ax_radar.transAxes,
            ha='center',
            va='top',
            color='#8A9BA8',
            fontsize=8.5,
        )

        # ==========================================
        # 模块 2：右侧科技感空心环形图 (镂空断点设计)
        # ==========================================
        cost_components = {
            '行驶磨损': main_result.get('distance_cost', 0),
            '电费/换电费': main_result.get('charging_cost', 0),
            '延误罚款': main_result.get('delay_penalty', 0),
            '未完成/死单罚款': main_result.get('failure_penalty', 0),
        }
        cost_components = {k: v for k, v in cost_components.items() if v > 0}

        if cost_components:
            pie_labels = list(cost_components.keys())
            pie_sizes = list(cost_components.values())

            # 高级莫兰迪/赛博配色：霓虹蓝、荧光薄荷、琥珀、珊瑚红
            pie_colors = ['#00B0FF', '#00E676', '#FDB338', '#FF5252'][:len(pie_sizes)]
            # 【核心视觉：炸开的间隙】
            explode = [0.03] * len(pie_sizes)

            wedges, texts, autotexts = ax_pie.pie(
                pie_sizes, labels=pie_labels, colors=pie_colors, explode=explode,
                autopct='%1.1f%%', startangle=140, pctdistance=0.75,
                textprops=dict(color="#8A9BA8", fontweight='bold', fontsize=11),
                wedgeprops=dict(width=0.25, edgecolor='#092B42', linewidth=1.5)  # width=0.25 让环变更细致！
            )

            # 内部百分比字体变白
            for autotext in autotexts:
                autotext.set_color('white')
                autotext.set_fontsize(10)
                autotext.set_fontweight('bold')

            # 中间的巨大数字面板
            total_cost_val = main_result.get('total_cost', 0)
            ax_pie.text(0, 0.1, "TOTAL COST", ha='center', va='center', color='#8A9BA8', fontsize=12, fontweight='bold')
            ax_pie.text(0, -0.15, f"{total_cost_val:.1f}", ha='center', va='center', color='#FDB338', fontsize=22,
                        fontweight='bold')

            ax_pie.set_title("主策略全域成本沙盘剖析", color='#F0F2F3', fontsize=15, fontweight='bold', pad=25)
        else:
            ax_pie.text(0.5, 0.5, '暂无成本数据', ha='center', va='center', color='#F0F2F3')

        plt.tight_layout()

        return fig, [ax_radar, ax_pie]

    def _plot_performance_dashboard_cost_legacy(self, main_result: Dict, baseline_results: List[Dict] = None, title: str = ""):
        """Render the scenario comparison dashboard with raw, labeled values."""
        import matplotlib.pyplot as plt
        import numpy as np
        import config

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        def number(value, default=0.0):
            try:
                if value is None or value == "":
                    return default
                return float(value)
            except (TypeError, ValueError):
                return default

        def charging_energy(events):
            rows = []
            if isinstance(events, dict):
                for item in events.values():
                    rows.extend(item if isinstance(item, list) else [item])
            elif isinstance(events, list):
                rows = events
            total = 0.0
            for row in rows:
                if isinstance(row, dict):
                    total += number(row.get("energy", row.get("charged_energy", row.get("amount", 0.0))))
            return total

        def enrich(result):
            data = dict(result or {})
            distance_cost = number(data.get("distance_cost"))
            if distance_cost <= 0 and number(data.get("total_distance")) > 0:
                distance_cost = number(data.get("total_distance")) * float(getattr(config, "COST_PER_KM", 2.0))

            energy = number(data.get("total_energy_charged"))
            if energy <= 0:
                energy = charging_energy(data.get("charging_events"))
            charging_cost = number(data.get("charging_cost"))
            if charging_cost <= 0 and energy > 0:
                charging_cost = energy * float(getattr(config, "CHARGING_COST_PER_KWH", 0.6072))

            delay_penalty = number(data.get("delay_penalty", data.get("delay_cost")))
            failed = int(number(data.get("failed_tasks")))
            pending = int(number(data.get("pending_tasks")))
            failure_penalty = number(data.get("failure_penalty"))
            if failure_penalty <= 0 and failed + pending > 0:
                failure_penalty = (failed + pending) * float(getattr(config, "FAILURE_PENALTY", 500.0))

            total_cost = number(data.get("total_cost"))
            if total_cost <= 0:
                total_cost = distance_cost + charging_cost + delay_penalty + failure_penalty

            completed = int(number(data.get("completed_tasks")))
            total_tasks = int(number(data.get("total_tasks", data.get("task_count"))))
            if total_tasks <= 0:
                total_tasks = completed + failed + pending
            completion_rate = number(data.get("completion_rate"))
            if completion_rate <= 1.0 and total_tasks > 0:
                completion_rate = completed / total_tasks * 100.0

            data.update(
                distance_cost=distance_cost,
                charging_cost=charging_cost,
                delay_penalty=delay_penalty,
                failure_penalty=failure_penalty,
                total_cost=total_cost,
                completed_tasks=completed,
                total_tasks=total_tasks,
                completion_rate=completion_rate,
            )
            return data

        current = enrich(main_result)
        baseline = enrich(baseline_results[0]) if baseline_results else None
        current_name = current.get("strategy", current.get("method", "当前策略"))
        baseline_name = baseline.get("strategy", baseline.get("method", "静态基准")) if baseline else "静态基准"
        if baseline and "GUROBI" in str(baseline_name).upper():
            baseline_name = "GUROBI 静态基准"

        fig = plt.figure(figsize=(14, 6.4))
        fig.patch.set_facecolor("#092B42")
        grid = fig.add_gridspec(1, 2, width_ratios=[1.18, 1.0], wspace=0.25, left=0.08, right=0.96, top=0.72, bottom=0.15)
        ax_compare = fig.add_subplot(grid[0, 0])
        ax_gap = fig.add_subplot(grid[0, 1])
        for ax in (ax_compare, ax_gap):
            ax.set_facecolor("#092B42")

        header = title or "策略对比分析"
        fig.text(0.50, 0.965, header, ha="center", va="center", color="#F0F2F3", fontsize=21, fontweight="bold")
        fig.text(0.50, 0.925, "同一 scenario 输入下的动态策略 vs 静态 Gurobi 基准", ha="center", color="#8A9BA8", fontsize=11)

        current_cost = current["total_cost"]
        baseline_cost = baseline["total_cost"] if baseline else 0.0
        gap = current_cost - baseline_cost if baseline else 0.0
        gap_color = "#FF5252" if gap > 0 else "#00E676"
        gap_word = "高于" if gap > 0 else "低于"
        if abs(gap) < 1e-9:
            gap_word = "持平"
            gap_color = "#FDB338"

        card_y = 0.865
        fig.text(0.27, card_y, f"{current_cost:.1f}", ha="center", color="#00D2FF", fontsize=22, fontweight="bold")
        fig.text(0.27, card_y - 0.035, f"当前运行: {current_name}", ha="center", color="#8A9BA8", fontsize=10)
        if baseline:
            fig.text(0.50, card_y, f"{baseline_cost:.1f}", ha="center", color="#FDB338", fontsize=22, fontweight="bold")
            fig.text(0.50, card_y - 0.035, baseline_name, ha="center", color="#8A9BA8", fontsize=10)
            fig.text(0.73, card_y, f"{gap:+.1f}", ha="center", color=gap_color, fontsize=22, fontweight="bold")
            fig.text(0.73, card_y - 0.035, f"总成本差距: 当前{gap_word}基准", ha="center", color="#8A9BA8", fontsize=10)

        metrics = [
            ("综合总成本", "total_cost", ""),
            ("行驶距离扣分", "distance_cost", "-"),
            ("补能花销扣分", "charging_cost", "-"),
            ("超时延误扣分", "delay_penalty", "-"),
            ("未完成/死单罚款", "failure_penalty", "-"),
        ]

        def metric_label(value, sign=""):
            if abs(value) < 1e-9:
                return "0.0"
            return f"{sign}{value:.1f}" if sign else f"{value:.1f}"

        labels = [item[0] for item in metrics]
        y = np.arange(len(metrics))
        current_values = [current[key] for _, key, _ in metrics]
        baseline_values = [baseline[key] if baseline else 0.0 for _, key, _ in metrics]
        max_value = max(current_values + baseline_values + [1.0])

        bar_h = 0.30
        ax_compare.barh(y - bar_h / 1.7, current_values, height=bar_h, color="#00D2FF", alpha=0.88, label=f"当前: {current_name}")
        if baseline:
            ax_compare.barh(y + bar_h / 1.7, baseline_values, height=bar_h, color="#FDB338", alpha=0.62, label=baseline_name)

        for idx, (_, _, sign) in enumerate(metrics):
            current_label = metric_label(current_values[idx], sign)
            ax_compare.text(current_values[idx] + max_value * 0.025, y[idx] - bar_h / 1.7, current_label, va="center", ha="left", color="#F0F2F3", fontsize=11, fontweight="bold")
            if baseline:
                baseline_label = metric_label(baseline_values[idx], sign)
                ax_compare.text(baseline_values[idx] + max_value * 0.025, y[idx] + bar_h / 1.7, baseline_label, va="center", ha="left", color="#F0F2F3", fontsize=11, fontweight="bold")

        ax_compare.set_yticks(y)
        ax_compare.set_yticklabels(labels, color="#F0F2F3", fontsize=12, fontweight="bold")
        ax_compare.invert_yaxis()
        ax_compare.set_xlim(0, max_value * 1.30)
        ax_compare.tick_params(axis="x", colors="#8A9BA8", labelsize=10)
        ax_compare.grid(axis="x", color="#105186", linestyle="--", linewidth=0.7, alpha=0.55)
        for spine in ax_compare.spines.values():
            spine.set_visible(False)
        ax_compare.set_title("奖惩项逐项对照", color="#F0F2F3", fontsize=16, fontweight="bold", pad=18)
        # The top summary uses the same colors, so no in-plot legend is needed.

        if baseline:
            gap_metrics = [("行驶距离", "distance_cost"), ("补能花销", "charging_cost"), ("超时延误", "delay_penalty"), ("未达成罚款", "failure_penalty")]
            gap_labels = [item[0] for item in gap_metrics]
            deltas = [current[key] - baseline[key] for _, key in gap_metrics]
            gap_y = np.arange(len(gap_metrics))
            max_gap = max([abs(value) for value in deltas] + [1.0])
            colors = ["#FF5252" if value > 0 else "#00E676" if value < 0 else "#8A9BA8" for value in deltas]

            ax_gap.axvline(0, color="#8A9BA8", linewidth=1.1, alpha=0.72)
            ax_gap.barh(gap_y, deltas, color=colors, alpha=0.88, height=0.42)
            for idx, value in enumerate(deltas):
                if abs(value) < 1e-9:
                    x = max_gap * 0.04
                    ha = "left"
                    color = "#8A9BA8"
                elif value > 0:
                    x = value + max_gap * 0.04
                    ha = "left"
                    color = "#FF5252"
                else:
                    x = value - max_gap * 0.04
                    ha = "right"
                    color = "#00E676"
                ax_gap.text(x, idx, f"{value:+.1f}", ha=ha, va="center", color=color, fontsize=12, fontweight="bold")

            ax_gap.set_yticks(gap_y)
            ax_gap.set_yticklabels(gap_labels, color="#F0F2F3", fontsize=12, fontweight="bold")
            ax_gap.invert_yaxis()
            ax_gap.set_xlim(-max_gap * 1.35, max_gap * 1.35)
            ax_gap.tick_params(axis="x", colors="#8A9BA8", labelsize=10)
            ax_gap.grid(axis="x", color="#105186", linestyle="--", linewidth=0.7, alpha=0.55)
            ax_gap.set_title("相对 Gurobi 的差距来源", color="#F0F2F3", fontsize=16, fontweight="bold", pad=18)

            largest_idx = int(np.argmax([abs(value) for value in deltas]))
            largest_label = gap_labels[largest_idx]
            largest_value = deltas[largest_idx]
            direction = "增加" if largest_value > 0 else "减少" if largest_value < 0 else "持平"
            ax_gap.text(0.5, 0.96, f"最大差距项: {largest_label} {direction} {abs(largest_value):.1f}", transform=ax_gap.transAxes, ha="center", va="center", color="#8A9BA8", fontsize=10)
        else:
            ax_gap.axis("off")
            ax_gap.text(0.5, 0.55, "暂无 Gurobi 基准", ha="center", va="center", color="#F0F2F3", fontsize=16, fontweight="bold")
            ax_gap.text(0.5, 0.45, "请选择标准/轻量对比场景并放入对应结果文件", ha="center", va="center", color="#8A9BA8", fontsize=11)

        for spine in ax_gap.spines.values():
            spine.set_visible(False)

        current_completion = current.get("completion_rate", 0.0)
        baseline_completion = baseline.get("completion_rate", 0.0) if baseline else 0.0
        footer = f"完成率: 当前 {current_completion:.1f}%" + (f" | Gurobi {baseline_completion:.1f}%" if baseline else "") + "    说明: 所有数值均来自同一 scenario；成本/罚款越低越好；红色表示当前策略更高，绿色表示当前策略更低。"
        fig.text(0.50, 0.055, footer, ha="center", color="#8A9BA8", fontsize=10)

        return fig, [ax_compare, ax_gap]

    def _plot_performance_dashboard_task_legacy(self, main_result: Dict, baseline_results: List[Dict] = None, title: str = ""):
        """Render fair scenario comparison metrics for dynamic strategy vs Gurobi.

        The comparison page deliberately avoids reward / penalty / cost-score bars.
        Different advanced solvers may optimize different objective functions, so
        the UI only compares common scenario outputs: task completion, task status
        composition, distance as an auxiliary metric, and Gurobi solve metadata.
        """
        import matplotlib.pyplot as plt
        import numpy as np
        import matplotlib.patches as mpatches
        import config

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        def number(value, default=0.0):
            try:
                if value is None or value == "":
                    return default
                return float(value)
            except (TypeError, ValueError):
                return default

        def integer(value, default=0):
            try:
                if value is None or value == "":
                    return default
                return int(float(value))
            except (TypeError, ValueError):
                return default

        def normalize(result):
            data = dict(result or {})
            completed = integer(data.get("completed_tasks"))
            failed = integer(data.get("failed_tasks"))
            pending = integer(
                data.get(
                    "pending_tasks",
                    data.get("unfinished_tasks", data.get("uncompleted_tasks", 0)),
                )
            )
            total = integer(data.get("total_tasks", data.get("task_count")))
            if total <= 0:
                total = completed + failed + pending
            if total > 0 and pending <= 0 and completed + failed < total:
                pending = total - completed - failed
            unserved = failed + pending

            completion_rate = number(data.get("completion_rate"))
            if 0 < completion_rate <= 1:
                completion_rate *= 100.0
            elif completion_rate <= 0 and total > 0:
                completion_rate = completed / total * 100.0

            distance = number(data.get("total_distance"))
            if distance <= 0:
                distance_cost = number(data.get("distance_cost"))
                cost_per_km = float(getattr(config, "COST_PER_KM", 2.0) or 2.0)
                if distance_cost > 0 and cost_per_km > 0:
                    distance = distance_cost / cost_per_km

            runtime = number(
                data.get(
                    "runtime",
                    data.get("solve_time_seconds", data.get("solve_time", data.get("time_elapsed", 0.0))),
                )
            )
            status = (
                data.get("solve_status")
                or data.get("status")
                or data.get("solver_status")
                or "N/A"
            )
            strategy = data.get("strategy", data.get("method", "当前策略"))
            if "GUROBI" in str(strategy).upper():
                strategy = "GUROBI 静态基准"

            data.update(
                strategy=strategy,
                completed_tasks=completed,
                failed_tasks=failed,
                pending_tasks=pending,
                unserved_tasks=unserved,
                total_tasks=total,
                completion_rate=completion_rate,
                total_distance=distance,
                runtime=runtime,
                solve_status=status,
            )
            return data

        current = normalize(main_result)
        baseline = normalize(baseline_results[0]) if baseline_results else None

        fig = plt.figure(figsize=(14, 6.4))
        fig.patch.set_facecolor("#092B42")
        grid = fig.add_gridspec(
            1, 2,
            width_ratios=[1.02, 1.12],
            wspace=0.28,
            left=0.08,
            right=0.96,
            top=0.68,
            bottom=0.18,
        )
        ax_rate = fig.add_subplot(grid[0, 0])
        ax_status = fig.add_subplot(grid[0, 1])
        for ax in (ax_rate, ax_status):
            ax.set_facecolor("#092B42")

        header = title or "策略对比分析"
        fig.text(0.50, 0.96, f"{header}：任务达成能力", ha="center", va="center",
                 color="#F0F2F3", fontsize=21, fontweight="bold")
        fig.text(
            0.50, 0.92,
            "同一 scenario 输入下，仅比较完成率、任务构成、里程与求解状态；奖惩分数不参与动态策略与 Gurobi 横向比较",
            ha="center", va="center", color="#8A9BA8", fontsize=10.5,
        )

        current_rate = current["completion_rate"]
        baseline_rate = baseline["completion_rate"] if baseline else 0.0
        gap = current_rate - baseline_rate if baseline else 0.0
        gap_color = "#00E676" if gap >= 0 else "#FF5252"

        fig.text(0.27, 0.85, f"{current_rate:.1f}%", ha="center", color="#00D2FF",
                 fontsize=26, fontweight="bold")
        fig.text(0.27, 0.815, f"当前运行：{current['strategy']}", ha="center",
                 color="#8A9BA8", fontsize=10)
        if baseline:
            fig.text(0.50, 0.85, f"{baseline_rate:.1f}%", ha="center",
                     color="#FDB338", fontsize=26, fontweight="bold")
            fig.text(0.50, 0.815, baseline["strategy"], ha="center",
                     color="#8A9BA8", fontsize=10)
            fig.text(0.73, 0.85, f"{gap:+.1f} pct", ha="center",
                     color=gap_color, fontsize=24, fontweight="bold")
            fig.text(0.73, 0.815, "完成率差距：当前 - Gurobi", ha="center",
                     color="#8A9BA8", fontsize=10)

        rows = [current] + ([baseline] if baseline else [])
        names = [row["strategy"] for row in rows]
        rates = [row["completion_rate"] for row in rows]
        colors = ["#00D2FF"] + (["#FDB338"] if baseline else [])
        y_pos = np.arange(len(rows))

        ax_rate.barh(y_pos, rates, color=colors, alpha=0.88, height=0.42)
        for idx, row in enumerate(rows):
            label = f"{row['completion_rate']:.1f}%  ({row['completed_tasks']}/{row['total_tasks']})"
            x = min(row["completion_rate"] + 2.0, 96.0)
            ax_rate.text(x, idx, label, va="center", ha="left",
                         color="#F0F2F3", fontsize=12, fontweight="bold")
        ax_rate.set_xlim(0, 105)
        ax_rate.set_yticks(y_pos)
        ax_rate.set_yticklabels(names, color="#F0F2F3", fontsize=12, fontweight="bold")
        ax_rate.invert_yaxis()
        ax_rate.tick_params(axis="x", colors="#8A9BA8", labelsize=10)
        ax_rate.grid(axis="x", color="#105186", linestyle="--", linewidth=0.7, alpha=0.55)
        ax_rate.set_title("完成率对比", color="#F0F2F3", fontsize=16, fontweight="bold", pad=18)
        for spine in ax_rate.spines.values():
            spine.set_visible(False)

        status_colors = {"completed": "#00E676", "failed": "#FF5252", "pending": "#8A9BA8"}
        max_total = max([row["total_tasks"] for row in rows] + [1])
        left = np.zeros(len(rows))
        segments = [
            ("已完成", "completed_tasks", status_colors["completed"]),
            ("失败", "failed_tasks", status_colors["failed"]),
            ("未完成", "pending_tasks", status_colors["pending"]),
        ]
        for label, key, color in segments:
            values = np.array([row[key] for row in rows], dtype=float)
            ax_status.barh(y_pos, values, left=left, color=color, alpha=0.88, height=0.42, label=label)
            for idx, value in enumerate(values):
                if value > 0:
                    text_x = left[idx] + value / 2
                    if value >= max_total * 0.08:
                        ax_status.text(text_x, idx, f"{int(value)}", ha="center", va="center",
                                       color="#092B42", fontsize=11, fontweight="bold")
                    else:
                        ax_status.text(left[idx] + value + max_total * 0.015, idx, f"{int(value)}",
                                       ha="left", va="center", color="#F0F2F3", fontsize=10, fontweight="bold")
            left += values

        for idx, row in enumerate(rows):
            ax_status.text(max_total * 1.02, idx, f"未达成 {row['unserved_tasks']}",
                           ha="left", va="center", color="#8A9BA8", fontsize=11)
        ax_status.set_xlim(0, max_total * 1.20)
        ax_status.set_yticks(y_pos)
        ax_status.set_yticklabels(names, color="#F0F2F3", fontsize=12, fontweight="bold")
        ax_status.invert_yaxis()
        ax_status.tick_params(axis="x", colors="#8A9BA8", labelsize=10)
        ax_status.grid(axis="x", color="#105186", linestyle="--", linewidth=0.7, alpha=0.55)
        ax_status.set_title("任务结果构成", color="#F0F2F3", fontsize=16, fontweight="bold", pad=18)
        for spine in ax_status.spines.values():
            spine.set_visible(False)

        handles = [mpatches.Patch(color=color, label=label) for label, _, color in segments]
        legend = ax_status.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.22),
                                  ncol=3, frameon=False, fontsize=10)
        for text in legend.get_texts():
            text.set_color("#F0F2F3")

        distance_line = f"辅助指标：总里程 当前 {current['total_distance']:.1f} km"
        if baseline:
            distance_gap = current["total_distance"] - baseline["total_distance"]
            distance_line += f" | Gurobi {baseline['total_distance']:.1f} km | 差值 {distance_gap:+.1f} km"
        solver_line = ""
        if baseline:
            solver_line = f"Gurobi 求解状态：{baseline['solve_status']} | 求解时间：{baseline['runtime']:.1f}s"
        fig.text(0.50, 0.085, distance_line, ha="center", color="#8A9BA8", fontsize=10)
        if solver_line:
            fig.text(0.50, 0.055, solver_line, ha="center", color="#8A9BA8", fontsize=10)

        return fig, [ax_rate, ax_status]

    def _plot_performance_dashboard_compact_legacy(self, main_result: Dict, baseline_results: List[Dict] = None, title: str = ""):
        """Render a compact, readable scenario comparison dashboard."""
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
        import config

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        def number(value, default=0.0):
            try:
                if value is None or value == "":
                    return default
                return float(value)
            except (TypeError, ValueError):
                return default

        def integer(value, default=0):
            try:
                if value is None or value == "":
                    return default
                return int(float(value))
            except (TypeError, ValueError):
                return default

        def normalize(result, fallback_name):
            data = dict(result or {})
            completed = integer(data.get("completed_tasks"))
            failed = integer(data.get("failed_tasks"))
            pending = integer(
                data.get(
                    "pending_tasks",
                    data.get("unfinished_tasks", data.get("uncompleted_tasks", 0)),
                )
            )
            total = integer(data.get("total_tasks", data.get("task_count")))
            if total <= 0:
                total = completed + failed + pending
            if total > 0 and pending <= 0 and completed + failed < total:
                pending = total - completed - failed

            completion_rate = number(data.get("completion_rate"))
            if 0 < completion_rate <= 1:
                completion_rate *= 100.0
            elif completion_rate <= 0 and total > 0:
                completion_rate = completed / total * 100.0

            distance = number(data.get("total_distance"))
            if distance <= 0:
                distance_cost = number(data.get("distance_cost"))
                cost_per_km = float(getattr(config, "COST_PER_KM", 2.0) or 2.0)
                if distance_cost > 0 and cost_per_km > 0:
                    distance = distance_cost / cost_per_km

            runtime = number(
                data.get(
                    "runtime",
                    data.get("solve_time_seconds", data.get("solve_time", data.get("time_elapsed", 0.0))),
                )
            )
            status = (
                data.get("solve_status")
                or data.get("status")
                or data.get("solver_status")
                or "N/A"
            )
            strategy = str(data.get("strategy", data.get("method", fallback_name)))
            if "GUROBI" in strategy.upper():
                strategy = "GUROBI 静态基准"

            return {
                "strategy": strategy,
                "completed": completed,
                "failed": failed,
                "pending": pending,
                "unserved": failed + pending,
                "total": total,
                "rate": completion_rate,
                "distance": distance,
                "runtime": runtime,
                "status": status,
            }

        current = normalize(main_result, "当前策略")
        baseline = normalize(baseline_results[0], "GUROBI 静态基准") if baseline_results else None
        rows = [current] + ([baseline] if baseline else [])

        fig = plt.figure(figsize=(14, 6.4))
        fig.patch.set_facecolor("#092B42")
        grid = fig.add_gridspec(
            1, 2,
            width_ratios=[1.0, 1.0],
            wspace=0.22,
            left=0.08,
            right=0.95,
            top=0.68,
            bottom=0.18,
        )
        ax_rate = fig.add_subplot(grid[0, 0])
        ax_status = fig.add_subplot(grid[0, 1])
        for ax in (ax_rate, ax_status):
            ax.set_facecolor("#092B42")
            ax.set_axis_off()

        header = title or "策略对比分析"
        fig.text(0.50, 0.955, f"{header}：任务达成能力", ha="center", va="center",
                 color="#F0F2F3", fontsize=21, fontweight="bold")
        fig.text(
            0.50, 0.915,
            "同一 scenario 输入下，只比较完成率、任务构成、里程与求解状态；奖惩分数不参与 Gurobi 横向比较",
            ha="center", va="center", color="#8A9BA8", fontsize=10.5,
        )

        gap = current["rate"] - baseline["rate"] if baseline else 0.0
        gap_color = "#00E676" if gap >= 0 else "#FF5252"
        fig.text(0.27, 0.85, f"{current['rate']:.1f}%", ha="center",
                 color="#00D2FF", fontsize=28, fontweight="bold")
        fig.text(0.27, 0.815, f"当前策略：{current['strategy']}", ha="center",
                 color="#8A9BA8", fontsize=10)
        if baseline:
            fig.text(0.50, 0.85, f"{baseline['rate']:.1f}%", ha="center",
                     color="#FDB338", fontsize=28, fontweight="bold")
            fig.text(0.50, 0.815, baseline["strategy"], ha="center",
                     color="#8A9BA8", fontsize=10)
            fig.text(0.73, 0.85, f"{gap:+.1f} pct", ha="center",
                     color=gap_color, fontsize=25, fontweight="bold")
            fig.text(0.73, 0.815, "完成率差距：当前 - Gurobi", ha="center",
                     color="#8A9BA8", fontsize=10)

        ax_rate.set_xlim(0, 1)
        ax_rate.set_ylim(0, 1)
        ax_rate.text(0.50, 0.95, "完成率对比", ha="center", va="center",
                     color="#F0F2F3", fontsize=17, fontweight="bold")

        rate_rows = [
            ("当前策略", current, "#00D2FF"),
            ("Gurobi基准", baseline, "#FDB338"),
        ] if baseline else [("当前策略", current, "#00D2FF")]
        y_values = [0.67, 0.38]
        for (label, row, color), y in zip(rate_rows, y_values):
            if not row:
                continue
            ax_rate.text(0.03, y + 0.065, label, ha="left", va="center",
                         color="#F0F2F3", fontsize=12, fontweight="bold")
            ax_rate.text(0.97, y + 0.065,
                         f"{row['completed']}/{row['total']}  {row['rate']:.1f}%",
                         ha="right", va="center", color=color, fontsize=13, fontweight="bold")
            ax_rate.add_patch(
                mpatches.FancyBboxPatch(
                    (0.03, y), 0.94, 0.075,
                    boxstyle="round,pad=0.006,rounding_size=0.018",
                    linewidth=1.0, edgecolor="#105186", facecolor="#0B354F", alpha=0.95,
                )
            )
            width = max(0.0, min(row["rate"], 100.0)) / 100.0 * 0.94
            ax_rate.add_patch(
                mpatches.FancyBboxPatch(
                    (0.03, y), width, 0.075,
                    boxstyle="round,pad=0.006,rounding_size=0.018",
                    linewidth=0, facecolor=color, alpha=0.88,
                )
            )

        ax_status.set_xlim(0, 1)
        ax_status.set_ylim(0, 1)
        ax_status.text(0.50, 0.95, "任务结果构成", ha="center", va="center",
                       color="#F0F2F3", fontsize=17, fontweight="bold")
        segments = [
            ("已完成", "completed", "#00E676"),
            ("失败", "failed", "#FF5252"),
            ("未完成", "pending", "#8A9BA8"),
        ]
        status_rows = [
            ("当前策略", current),
            ("Gurobi基准", baseline),
        ] if baseline else [("当前策略", current)]
        for (label, row), y in zip(status_rows, y_values):
            if not row:
                continue
            ax_status.text(0.03, y + 0.065, label, ha="left", va="center",
                           color="#F0F2F3", fontsize=12, fontweight="bold")
            ax_status.text(0.97, y + 0.065,
                           f"未达成 {row['unserved']}",
                           ha="right", va="center", color="#8A9BA8", fontsize=12)
            ax_status.add_patch(
                mpatches.FancyBboxPatch(
                    (0.03, y), 0.94, 0.075,
                    boxstyle="round,pad=0.006,rounding_size=0.018",
                    linewidth=1.0, edgecolor="#105186", facecolor="#0B354F", alpha=0.95,
                )
            )
            cursor = 0.03
            total = max(row["total"], 1)
            for seg_label, key, color in segments:
                value = row[key]
                width = value / total * 0.94
                if width <= 0:
                    continue
                ax_status.add_patch(
                    mpatches.Rectangle(
                        (cursor, y), width, 0.075,
                        linewidth=0, facecolor=color, alpha=0.9,
                    )
                )
                if width >= 0.08:
                    ax_status.text(cursor + width / 2, y + 0.038, str(value),
                                   ha="center", va="center", color="#092B42",
                                   fontsize=11, fontweight="bold")
                cursor += width

        legend_x = 0.18
        for idx, (seg_label, _, color) in enumerate(segments):
            x = legend_x + idx * 0.24
            ax_status.add_patch(mpatches.Rectangle((x, 0.16), 0.035, 0.028, color=color, alpha=0.9))
            ax_status.text(x + 0.045, 0.174, seg_label, ha="left", va="center",
                           color="#F0F2F3", fontsize=10)

        distance_line = f"辅助指标：总里程 当前 {current['distance']:.1f} km"
        if baseline:
            distance_gap = current["distance"] - baseline["distance"]
            distance_line += f" | Gurobi {baseline['distance']:.1f} km | 差值 {distance_gap:+.1f} km"
        fig.text(0.50, 0.085, distance_line, ha="center", color="#8A9BA8", fontsize=10)
        if baseline:
            fig.text(0.50, 0.055,
                     f"Gurobi 求解状态：{baseline['status']} | 求解时间：{baseline['runtime']:.1f}s",
                     ha="center", color="#8A9BA8", fontsize=10)

        return fig, [ax_rate, ax_status]

    def plot_performance_dashboard(self, main_result: Dict, baseline_results: List[Dict] = None, title: str = ""):
        """Render objective scenario comparison for dynamic strategy vs Gurobi.

        This dashboard intentionally avoids cross-solver reward scores. It uses
        comparable outputs only: task fulfillment, path length, timeliness,
        charging pressure, and solver metadata.
        """
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
        import config

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        def number(value, default=0.0):
            try:
                if value is None or value == "":
                    return default
                return float(value)
            except (TypeError, ValueError):
                return default

        def integer(value, default=0):
            try:
                if value is None or value == "":
                    return default
                return int(float(value))
            except (TypeError, ValueError):
                return default

        def iter_events(events):
            if isinstance(events, dict):
                for value in events.values():
                    if isinstance(value, list):
                        for item in value:
                            yield item
                    else:
                        yield value
            elif isinstance(events, list):
                for item in events:
                    yield item

        def charging_stats(data):
            total_energy = number(data.get("total_energy_charged"))
            event_count = integer(data.get("charging_count", data.get("charging_events_count")))
            wait_time = number(data.get("charging_wait_time", data.get("total_wait_time")))
            events = list(iter_events(data.get("charging_events")))
            if events:
                event_count = max(event_count, len(events))
                if total_energy <= 0:
                    total_energy = sum(
                        number(event.get("energy", event.get("charged_energy", event.get("amount", 0.0))))
                        for event in events
                        if isinstance(event, dict)
                    )
                if wait_time <= 0:
                    wait_time = sum(
                        number(event.get("wait_time", event.get("queue_wait", event.get("waiting_time", 0.0))))
                        for event in events
                        if isinstance(event, dict)
                    )
            return event_count, total_energy, wait_time

        def task_delay_stats(data, completed, total):
            avg_delay = number(data.get("avg_delay"))
            timeout_count = integer(data.get("timeout_tasks", data.get("late_tasks")))
            task_rows = data.get("task_results", []) or []
            delays = []
            if isinstance(task_rows, list):
                for row in task_rows:
                    if not isinstance(row, dict):
                        continue
                    delay = number(row.get("delay", row.get("delay_time", row.get("lateness", 0.0))))
                    status = str(row.get("status", "")).upper()
                    if delay > 0:
                        delays.append(delay)
                    elif status in {"TIMEOUT", "TIMED_OUT", "LATE"}:
                        timeout_count += 1
                if avg_delay <= 0 and delays:
                    avg_delay = sum(delays) / len(delays)
                timeout_count = max(timeout_count, len(delays))
            if timeout_count <= 0:
                delay_penalty = number(data.get("delay_penalty", data.get("delay_cost")))
                penalty_per_min = float(getattr(config, "DELAY_PENALTY_PER_MINUTE", 4.0) or 4.0)
                if delay_penalty > 0 and penalty_per_min > 0 and avg_delay > 0:
                    timeout_count = max(1, round(delay_penalty / penalty_per_min / avg_delay))
            return avg_delay, min(timeout_count, max(total, completed))

        def normalize(result, fallback_name):
            data = dict(result or {})
            completed = integer(data.get("completed_tasks"))
            failed = integer(data.get("failed_tasks"))
            pending = integer(
                data.get(
                    "pending_tasks",
                    data.get("unfinished_tasks", data.get("uncompleted_tasks", 0)),
                )
            )
            total = integer(data.get("total_tasks", data.get("task_count")))
            if total <= 0:
                total = completed + failed + pending
            if total > 0 and pending <= 0 and completed + failed < total:
                pending = total - completed - failed

            rate = number(data.get("completion_rate"))
            if 0 < rate <= 1:
                rate *= 100.0
            elif rate <= 0 and total > 0:
                rate = completed / total * 100.0

            distance = number(data.get("total_distance"))
            if distance <= 0:
                distance_cost = number(data.get("distance_cost"))
                cost_per_km = float(getattr(config, "COST_PER_KM", 2.0) or 2.0)
                if distance_cost > 0 and cost_per_km > 0:
                    distance = distance_cost / cost_per_km

            charge_count, charge_energy, charge_wait = charging_stats(data)
            avg_delay, timeout_count = task_delay_stats(data, completed, total)
            strategy = str(data.get("strategy", data.get("method", fallback_name)))
            if "GUROBI" in strategy.upper():
                strategy = "GUROBI 静态基准"
            status = data.get("solve_status") or data.get("status") or data.get("solver_status") or "N/A"
            runtime = number(data.get("runtime", data.get("solve_time_seconds", data.get("solve_time", 0.0))))

            return {
                "strategy": strategy,
                "completed": completed,
                "failed": failed,
                "pending": pending,
                "unserved": failed + pending,
                "total": total,
                "rate": rate,
                "distance": distance,
                "distance_per_task": distance / completed if completed > 0 else 0.0,
                "avg_delay": avg_delay,
                "timeout_count": timeout_count,
                "charge_count": charge_count,
                "charge_energy": charge_energy,
                "charge_wait": charge_wait,
                "runtime": runtime,
                "status": status,
            }

        current = normalize(main_result, "当前策略")
        baseline = normalize(baseline_results[0], "GUROBI 静态基准") if baseline_results else None
        rows = [current] + ([baseline] if baseline else [])

        fig = plt.figure(figsize=(14, 6.4))
        fig.patch.set_facecolor("#092B42")
        grid = fig.add_gridspec(
            2, 2,
            height_ratios=[0.78, 1.15],
            width_ratios=[1.0, 1.0],
            hspace=0.36,
            wspace=0.22,
            left=0.08,
            right=0.95,
            top=0.74,
            bottom=0.15,
        )
        ax_task = fig.add_subplot(grid[0, 0])
        ax_path = fig.add_subplot(grid[0, 1])
        ax_time = fig.add_subplot(grid[1, 0])
        ax_charge = fig.add_subplot(grid[1, 1])
        axes = [ax_task, ax_path, ax_time, ax_charge]
        for ax in axes:
            ax.set_facecolor("#092B42")
            ax.set_axis_off()

        header = title or "策略对比分析"
        fig.text(0.50, 0.955, f"{header}：静态基准差距分析", ha="center", va="center",
                 color="#F0F2F3", fontsize=21, fontweight="bold")
        fig.text(
            0.50, 0.915,
            "同一 scenario 输入下比较任务达成、路径、时效与补能压力；不使用跨算法奖惩总分",
            ha="center", va="center", color="#8A9BA8", fontsize=10.5,
        )

        gap = current["rate"] - baseline["rate"] if baseline else 0.0
        gap_color = "#00E676" if gap >= 0 else "#FF5252"
        fig.text(0.25, 0.845, f"{current['rate']:.1f}%", ha="center",
                 color="#00D2FF", fontsize=27, fontweight="bold")
        fig.text(0.25, 0.812, f"当前策略：{current['strategy']}", ha="center",
                 color="#8A9BA8", fontsize=10)
        if baseline:
            fig.text(0.50, 0.845, f"{baseline['rate']:.1f}%", ha="center",
                     color="#FDB338", fontsize=27, fontweight="bold")
            fig.text(0.50, 0.812, baseline["strategy"], ha="center",
                     color="#8A9BA8", fontsize=10)
            fig.text(0.75, 0.845, f"{gap:+.1f} pct", ha="center",
                     color=gap_color, fontsize=24, fontweight="bold")
            fig.text(0.75, 0.812, "完成率差距：当前 - Gurobi", ha="center",
                     color="#8A9BA8", fontsize=10)

        def draw_card(ax, title_text):
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.add_patch(
                mpatches.FancyBboxPatch(
                    (0.0, 0.0), 1.0, 1.0,
                    boxstyle="round,pad=0.016,rounding_size=0.025",
                    linewidth=1.0, edgecolor="#105186", facecolor="#0A3049", alpha=0.72,
                )
            )
            ax.text(0.05, 0.88, title_text, ha="left", va="center",
                    color="#F0F2F3", fontsize=15, fontweight="bold")

        def progress(ax, y, label, value, total, color, note=""):
            width = 0.58
            ax.text(0.07, y + 0.095, label, ha="left", va="center",
                    color="#F0F2F3", fontsize=10.5, fontweight="bold")
            ax.text(0.93, y + 0.095, note, ha="right", va="center",
                    color=color, fontsize=11.5, fontweight="bold")
            ax.add_patch(mpatches.FancyBboxPatch((0.33, y), width, 0.055,
                         boxstyle="round,pad=0.006,rounding_size=0.016",
                         linewidth=1.0, edgecolor="#105186", facecolor="#0B354F", alpha=0.95))
            fill = 0.0 if total <= 0 else max(0.0, min(value / total, 1.0)) * width
            ax.add_patch(mpatches.FancyBboxPatch((0.33, y), fill, 0.055,
                         boxstyle="round,pad=0.006,rounding_size=0.016",
                         linewidth=0, facecolor=color, alpha=0.88))

        draw_card(ax_task, "任务达成")
        progress(ax_task, 0.58, "当前策略", current["completed"], max(current["total"], 1),
                 "#00D2FF", f"{current['completed']}/{current['total']} | 未达成 {current['unserved']}")
        if baseline:
            progress(ax_task, 0.34, "Gurobi", baseline["completed"], max(baseline["total"], 1),
                     "#FDB338", f"{baseline['completed']}/{baseline['total']} | 未达成 {baseline['unserved']}")
        ax_task.text(0.07, 0.15, "完成率用于衡量任务覆盖能力；失败/未完成反映调度资源不足或路径不可达。",
                     ha="left", va="center", color="#8A9BA8", fontsize=9.5)

        draw_card(ax_path, "路径质量")
        path_items = [
            ("总里程", current["distance"], baseline["distance"] if baseline else None, "km", False),
            ("单均里程", current["distance_per_task"], baseline["distance_per_task"] if baseline else None, "km/单", False),
        ]
        for idx, (label, cur_val, base_val, unit, higher_better) in enumerate(path_items):
            y = 0.60 - idx * 0.25
            ax_path.text(0.07, y, label, ha="left", va="center",
                         color="#F0F2F3", fontsize=11, fontweight="bold")
            ax_path.text(0.47, y, f"{cur_val:.1f} {unit}", ha="right", va="center",
                         color="#00D2FF", fontsize=12, fontweight="bold")
            if base_val is not None:
                delta = cur_val - base_val
                color = "#00E676" if delta <= 0 else "#FF5252"
                ax_path.text(0.66, y, f"{base_val:.1f}", ha="right", va="center",
                             color="#FDB338", fontsize=12, fontweight="bold")
                ax_path.text(0.93, y, f"{delta:+.1f}", ha="right", va="center",
                             color=color, fontsize=12, fontweight="bold")
        ax_path.text(0.47, 0.80, "当前", ha="right", color="#8A9BA8", fontsize=9)
        ax_path.text(0.66, 0.80, "Gurobi", ha="right", color="#8A9BA8", fontsize=9)
        ax_path.text(0.93, 0.80, "差值", ha="right", color="#8A9BA8", fontsize=9)
        ax_path.text(0.07, 0.15, "路径越短通常越优；若当前更短但完成率更低，说明可能牺牲覆盖率换取短路径。",
                     ha="left", va="center", color="#8A9BA8", fontsize=9.5)

        draw_card(ax_time, "时效表现")
        time_items = [
            ("平均延误", current["avg_delay"], baseline["avg_delay"] if baseline else None, "min"),
            ("超时任务", current["timeout_count"], baseline["timeout_count"] if baseline else None, "单"),
            ("未达成任务", current["unserved"], baseline["unserved"] if baseline else None, "单"),
        ]
        for idx, (label, cur_val, base_val, unit) in enumerate(time_items):
            y = 0.68 - idx * 0.18
            ax_time.text(0.07, y, label, ha="left", va="center",
                         color="#F0F2F3", fontsize=11, fontweight="bold")
            ax_time.text(0.46, y, f"{cur_val:.1f} {unit}", ha="right", va="center",
                         color="#00D2FF", fontsize=12, fontweight="bold")
            if base_val is not None:
                delta = cur_val - base_val
                color = "#00E676" if delta <= 0 else "#FF5252"
                ax_time.text(0.65, y, f"{base_val:.1f}", ha="right", va="center",
                             color="#FDB338", fontsize=12, fontweight="bold")
                ax_time.text(0.93, y, f"{delta:+.1f}", ha="right", va="center",
                             color=color, fontsize=12, fontweight="bold")
        ax_time.text(0.46, 0.84, "当前", ha="right", color="#8A9BA8", fontsize=9)
        ax_time.text(0.65, 0.84, "Gurobi", ha="right", color="#8A9BA8", fontsize=9)
        ax_time.text(0.93, 0.84, "差值", ha="right", color="#8A9BA8", fontsize=9)
        ax_time.text(0.07, 0.13, "时效差距通常来自动态任务未知、车辆分配局部最优或补能等待造成的时间损失。",
                     ha="left", va="center", color="#8A9BA8", fontsize=9.5)

        draw_card(ax_charge, "补能压力与求解信息")
        charge_items = [
            ("补能次数", current["charge_count"], baseline["charge_count"] if baseline else None, "次"),
            ("补能量", current["charge_energy"], baseline["charge_energy"] if baseline else None, "kWh"),
            ("等待时间", current["charge_wait"], baseline["charge_wait"] if baseline else None, "min"),
        ]
        for idx, (label, cur_val, base_val, unit) in enumerate(charge_items):
            y = 0.60 - idx * 0.17
            ax_charge.text(0.07, y, label, ha="left", va="center",
                           color="#F0F2F3", fontsize=11, fontweight="bold")
            ax_charge.text(0.46, y, f"{cur_val:.1f} {unit}", ha="right", va="center",
                           color="#00D2FF", fontsize=12, fontweight="bold")
            if base_val is not None:
                delta = cur_val - base_val
                color = "#00E676" if delta <= 0 else "#FF5252"
                ax_charge.text(0.65, y, f"{base_val:.1f}", ha="right", va="center",
                               color="#FDB338", fontsize=12, fontweight="bold")
                ax_charge.text(0.93, y, f"{delta:+.1f}", ha="right", va="center",
                               color=color, fontsize=12, fontweight="bold")
        ax_charge.text(0.46, 0.76, "当前", ha="right", color="#8A9BA8", fontsize=9)
        ax_charge.text(0.65, 0.76, "Gurobi", ha="right", color="#8A9BA8", fontsize=9)
        ax_charge.text(0.93, 0.76, "差值", ha="right", color="#8A9BA8", fontsize=9)
        if baseline:
            ax_charge.text(0.07, 0.13, f"Gurobi 状态：{baseline['status']} | 求解时间：{baseline['runtime']:.1f}s",
                           ha="left", va="center", color="#8A9BA8", fontsize=9.5)
        else:
            ax_charge.text(0.07, 0.13, "未加载 Gurobi 基准，仅显示当前策略客观指标。",
                           ha="left", va="center", color="#8A9BA8", fontsize=9.5)

        if baseline:
            reasons = []
            if current["unserved"] > baseline["unserved"]:
                reasons.append("未达成任务更多")
            if current["distance"] > baseline["distance"] * 1.05:
                reasons.append("路径绕行更明显")
            if current["avg_delay"] > baseline["avg_delay"] + 1e-6:
                reasons.append("平均延误更高")
            if current["charge_count"] > baseline["charge_count"]:
                reasons.append("补能次数更多")
            if not reasons:
                reasons.append("主要差距较小或体现在局部路径安排")
            fig.text(0.50, 0.065, "差距原因摘要：" + "、".join(reasons),
                     ha="center", color="#FDB338", fontsize=10.5, fontweight="bold")
        fig.text(0.50, 0.035,
                 "说明：绿色差值表示当前策略在该指标上更低/更少，红色表示更高/更多；里程、延误、未达成和补能压力越低越好。",
                 ha="center", color="#8A9BA8", fontsize=9.5)

        return fig, axes

    def plot_strategy_score_dashboard(self, result: Dict, title: str = "策略评分分析"):
        """Render the normal-simulation score explanation dashboard.

        This is a presentation-layer score: rewards are shown as positive bars,
        and operational costs / penalties are shown as deductions.  It does not
        replace the simulator's original total_cost metric.
        """
        import matplotlib.pyplot as plt
        import numpy as np
        import config

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        fig = plt.figure(figsize=(14, 6.2))
        fig.patch.set_facecolor('#092B42')
        grid = fig.add_gridspec(
            1, 2,
            width_ratios=[1.16, 1.0],
            wspace=0.30,
            left=0.15,
            right=0.96,
            top=0.76,
            bottom=0.14,
        )
        ax_score = fig.add_subplot(grid[0, 0])
        ax_info = fig.add_subplot(grid[0, 1])
        for ax in (ax_score, ax_info):
            ax.set_facecolor('#092B42')

        task_rows = result.get("task_results", []) or []
        completed_rows = [
            row for row in task_rows
            if str(row.get("status", "")).upper() == "COMPLETED"
        ]
        completed_weight = sum(float(row.get("weight", 0.0) or 0.0) for row in completed_rows)
        task_reward = completed_weight * float(getattr(config, "VALUE_PER_KG", 0.6))
        early_bonus = float(result.get("early_bonus", 0.0) or 0.0)

        def _charging_energy_from_events(events):
            if not events:
                return 0.0
            rows = []
            if isinstance(events, dict):
                for value in events.values():
                    rows.extend(value if isinstance(value, list) else [value])
            elif isinstance(events, list):
                rows = events
            total = 0.0
            for row in rows:
                if isinstance(row, dict):
                    total += float(row.get("energy", row.get("charged_energy", row.get("amount", 0.0))) or 0.0)
            return total

        if result.get("distance_cost") is not None:
            distance_cost = float(result.get("distance_cost", 0.0) or 0.0)
        else:
            distance_cost = float(result.get("total_distance", 0.0) or 0.0) * float(getattr(config, "COST_PER_KM", 1.0))
        energy = float(result.get("total_energy_charged", 0.0) or 0.0)
        if energy <= 0:
            energy = _charging_energy_from_events(result.get("charging_events"))
        charging_cost = float(result.get("charging_cost", 0.0) or 0.0)
        if charging_cost <= 0 and energy > 0:
            charging_cost = energy * float(getattr(config, "CHARGING_COST_PER_KWH", 1.5))
        delay_penalty = float(result.get("delay_penalty", result.get("delay_cost", 0.0)) or 0.0)
        completed = int(result.get("completed_tasks", 0) or 0)
        failed = int(result.get("failed_tasks", 0) or 0)
        pending = int(result.get("pending_tasks", 0) or 0)
        unserved = failed + pending
        if result.get("failure_penalty") is not None:
            failure_penalty = float(result.get("failure_penalty", 0.0) or 0.0)
        else:
            failure_penalty = unserved * float(getattr(config, "FAILURE_PENALTY", 500.0))
        final_score = (
            task_reward
            + early_bonus
            - distance_cost
            - charging_cost
            - delay_penalty
            - failure_penalty
        )

        items = [
            ("任务基础收益", task_reward, "#00E676"),
            ("提前完成奖励", early_bonus, "#69F0AE"),
            ("行驶距离扣分", -distance_cost, "#00B0FF"),
            ("补能花销扣分", -charging_cost, "#FDB338"),
            ("超时延误扣分", -delay_penalty, "#FFAB40"),
            ("失败/未完成扣分", -failure_penalty, "#FF5252"),
        ]
        labels = [item[0] for item in items]
        values = [item[1] for item in items]
        colors = [item[2] for item in items]
        y_pos = np.arange(len(items))
        max_abs = max(abs(value) for value in values + [1.0])

        ax_score.axvline(0, color="#8A9BA8", linewidth=1.1, alpha=0.72)
        ax_score.barh(y_pos, values, color=colors, alpha=0.0, height=0.62)
        for y, value, color in zip(y_pos, values, colors):
            if abs(value) < 1e-9:
                text_x = max_abs * 0.035
                ha = "left"
            elif value > 0:
                text_x = value + max_abs * 0.035
                ha = "left"
            else:
                text_x = value - max_abs * 0.035
                ha = "right"
            ax_score.text(
                text_x,
                y,
                f"{value:+.1f}",
                va="center",
                ha=ha,
                color=color,
                fontsize=13,
                fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.18", facecolor="#092B42", edgecolor="none", alpha=0.92),
            )
        ax_score.set_yticks(y_pos)
        ax_score.set_yticklabels(labels, color="#F0F2F3", fontsize=14)
        ax_score.invert_yaxis()
        ax_score.set_xlim(-max_abs * 1.35, max_abs * 1.18)
        ax_score.tick_params(axis="x", colors="#8A9BA8", labelsize=11)
        ax_score.grid(axis="x", color="#105186", linestyle="--", linewidth=0.6, alpha=0.5)
        for spine in ax_score.spines.values():
            spine.set_visible(False)
        ax_score.set_title("奖惩得分流水", color="#F0F2F3", fontsize=18, fontweight="bold", pad=16)

        ax_info.axis("off")
        strategy_name = result.get("strategy", result.get("method", "当前策略"))
        fig.text(0.5, 0.955, title, ha="center", va="center", color="#F0F2F3", fontsize=20, fontweight="bold")
        fig.text(0.5, 0.905, "FINAL SCORE", ha="center", va="center", color="#8A9BA8", fontsize=12, fontweight="bold")
        fig.text(0.5, 0.855, f"{final_score:.1f}", ha="center", va="center", color="#FDB338", fontsize=34, fontweight="bold")
        ax_info.text(0.5, 0.94, str(strategy_name), ha="center", va="center", color="#8A9BA8", fontsize=12)

        total_tasks = int(result.get("total_tasks", 0) or result.get("task_count", 0) or len(task_rows) or completed + unserved)
        completion_rate = float(result.get("completion_rate", 0.0) or 0.0)
        total_distance = float(result.get("total_distance", 0.0) or 0.0)
        avg_delay = float(result.get("avg_delay", 0.0) or 0.0)

        cards = [
            ("任务完成", f"{completed}/{total_tasks}", f"未达成 {unserved}"),
            ("完成率", f"{completion_rate:.1f}%", "任务完成比例"),
            ("时效表现", f"{avg_delay:.1f} min", "平均延误"),
            ("行驶路径", f"{total_distance:.1f} km", f"扣分 {distance_cost:.1f}"),
            ("补能表现", f"{energy:.1f} kWh", f"扣分 {charging_cost:.1f}"),
        ]
        y = 0.79
        for label, value, sub in cards:
            ax_info.text(0.08, y, label, ha="left", va="center", color="#8A9BA8", fontsize=12, fontweight="bold")
            ax_info.text(0.50, y, value, ha="center", va="center", color="#F0F2F3", fontsize=16, fontweight="bold")
            ax_info.text(0.92, y, sub, ha="right", va="center", color="#8A9BA8", fontsize=11)
            ax_info.plot([0.06, 0.94], [y - 0.045, y - 0.045], color="#105186", linewidth=0.8, alpha=0.65)
            y -= 0.145

        fig.text(
            0.5,
            0.045,
            "最终得分 = 任务基础收益 + 提前完成奖励 - 行驶距离扣分 - 补能花销扣分 - 超时延误扣分 - 失败/未完成扣分",
            ha="center",
            color="#8A9BA8",
            fontsize=10,
        )
        return fig, [ax_score, ax_info]

    # -------------------------------------------------------------------------
    # 以下方法保留了你原有的逻辑，但可以在主 UI 程序中直接通过 FigureCanvasQTAgg 嵌入
    # -------------------------------------------------------------------------

    def plot_simulation_history(self, history: Dict, title: str = "Simulation Progress", save_path: str = None):
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        time = history['time']

        ax1 = axes[0, 0]
        ax1.plot(time, history['pending_tasks'], 'b-', label='Pending', linewidth=2)
        ax1.plot(time, history['completed_tasks'], 'g-', label='Completed', linewidth=2)
        ax1.plot(time, history['failed_tasks'], 'r-', label='Failed', linewidth=2)
        ax1.set_xlabel('Time (minutes)')
        ax1.set_ylabel('Number of Tasks')
        ax1.set_title('Task Status Over Time')
        ax1.legend()
        ax1.grid(True, alpha=0.3)

        ax2 = axes[0, 1]
        ax2.plot(time, history['avg_battery'], 'orange', linewidth=2)
        ax2.fill_between(time, 0, history['avg_battery'], alpha=0.3, color='orange')
        ax2.set_xlabel('Time (minutes)')
        ax2.set_ylabel('Average Battery (kWh)')
        ax2.set_title('Fleet Average Battery Level')
        ax2.grid(True, alpha=0.3)

        ax3 = axes[1, 0]
        ax3.bar(time, history['vehicles_charging'], width=config.TIME_STEP*0.8, color='purple', alpha=0.7)
        ax3.set_xlabel('Time (minutes)')
        ax3.set_ylabel('Vehicles Charging')
        ax3.set_title('Number of Vehicles Charging')
        ax3.grid(True, alpha=0.3)

        ax4 = axes[1, 1]
        completed = history['completed_tasks']
        failed = history['failed_tasks']
        ax4.fill_between(time, 0, completed, alpha=0.5, color='green', label='Completed')
        ax4.fill_between(time, completed, [c+f for c, f in zip(completed, failed)], alpha=0.5, color='red', label='Failed')
        ax4.set_xlabel('Time (minutes)')
        ax4.set_ylabel('Cumulative Tasks')
        ax4.set_title('Cumulative Task Completion')
        ax4.legend()
        ax4.grid(True, alpha=0.3)

        plt.suptitle(title, fontsize=14, fontweight='bold')
        plt.tight_layout()
        if save_path: plt.savefig(save_path, dpi=150, bbox_inches='tight')
        return fig, axes



    def plot_cost_breakdown(self, results: Dict, title: str = "Cost Breakdown", save_path: str = None):
        """绘制各项惩罚与成本的占比饼图"""
        fig, ax = plt.subplots(figsize=(8, 6))

        cost_components = {
            'Distance Cost': results.get('distance_cost', 0),
            'Charging Cost': results.get('charging_cost', 0),
            'Delay Penalty': results.get('delay_penalty', 0),
            'Failure/Timeout Penalty': results.get('failure_penalty', 0)
        }

        # 过滤掉为0的项
        cost_components = {k: v for k, v in cost_components.items() if v > 0}

        if cost_components:
            labels = list(cost_components.keys())
            sizes = list(cost_components.values())
            # 使用高级色卡：蓝、绿、橙、红
            colors = ['#3498db', '#2ecc71', '#f39c12', '#e74c3c']
            explode = [0.05] * len(labels)  # 让饼图分裂一点点，更有立体感

            ax.pie(sizes, explode=explode, labels=labels, colors=colors[:len(labels)],
                   autopct='%1.1f%%', shadow=True, startangle=90, textprops={'fontsize': 10, 'weight': 'bold'})
            ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        else:
            ax.text(0.5, 0.5, 'No cost data available', ha='center', va='center', fontsize=12)

        plt.tight_layout()
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
        return fig, ax

    def plot_industrial_routes(self, engine, results, title="全域轨迹拓扑图 (流光溢彩霓虹版)", icons=None):
        """工业级深蓝风：Neon Glow 霓虹发光轨迹法 (自然叠加高频路段) + 修复充电站图标"""
        import matplotlib.pyplot as plt
        from matplotlib.offsetbox import OffsetImage, AnnotationBbox
        from PIL import Image

        # 【修复中文乱码的终极咒语】
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'SimSun']
        plt.rcParams['axes.unicode_minus'] = False

        fig, ax = plt.subplots(figsize=(12.5, 8))
        fig.patch.set_facecolor('#092B42')
        ax.set_facecolor('#092B42')

        pos = engine.graph.node_positions
        display_projector = DisplayCoordinateProjector(
            pos,
            DisplayCoordinateProjector.graph_edge_pairs(engine.graph),
        )

        # 1. 绘制底层微光蛛网 (体现图结构基建)
        try:
            for u, v in engine.graph.graph.edges():
                if u in pos and v in pos:
                    x_vals = [pos[u][0], pos[v][0]]
                    y_vals = [pos[u][1], pos[v][1]]
                    ax.plot(x_vals, y_vals, color='#F0F2F3', linewidth=0.8, alpha=0.15, zorder=1)
        except Exception:
            pass

        # 2. 提取连续轨迹并使用“叠加发光(Neon Glow)”技术渲染
        # 高级赛博色卡：亮青、亮橙、荧光绿、紫、亮粉、荧光黄
        colors = ['#00D2FF', '#FDB338', '#00E676', '#B388FF', '#FF3366', '#EEFF41']
        has_lines = False

        if 'history' in results and 'vehicles_snapshot' in results['history']:
            snapshots = results['history']['vehicles_snapshot']
            trajectories = {}
            for snap in snapshots:
                for v_id, v_info in snap.items():
                    if v_id not in trajectories:
                        trajectories[v_id] = {'x': [], 'y': []}
                    if not trajectories[v_id]['x'] or (
                            trajectories[v_id]['x'][-1] != v_info['x'] or trajectories[v_id]['y'][-1] != v_info['y']):
                        trajectories[v_id]['x'].append(v_info['x'])
                        trajectories[v_id]['y'].append(v_info['y'])

            for i, (v_id, traj) in enumerate(trajectories.items()):
                if len(traj['x']) > 1:
                    line_color = colors[i % len(colors)]

                    # 🚀 黑科技：画三次，形成流光溢彩的霓虹灯效果 (Neon Glow)
                    # 第一层：泛光层 (宽度从12微调到10，透明度0.08，减少拐角断层)
                    ax.plot(traj['x'], traj['y'], color=line_color, linewidth=10, alpha=0.08, zorder=2,
                            solid_capstyle='round', solid_joinstyle='round')
                    # 第二层：中间过渡层 (宽度从5调到4)
                    ax.plot(traj['x'], traj['y'], color=line_color, linewidth=4, alpha=0.25, zorder=3,
                            solid_capstyle='round', solid_joinstyle='round')
                    # 第三层：核心发光层
                    ax.plot(traj['x'], traj['y'], color=line_color, linewidth=1.5, alpha=0.9, zorder=4,
                            label=f'Fleet V-{v_id}', solid_capstyle='round', solid_joinstyle='round')
                    has_lines = True

        self._draw_task_status_points(
            ax,
            tasks=getattr(engine, "all_tasks", []),
            pos=pos,
            display_projector=display_projector,
            zorder=5,
        )

        # 3. 绘制贴图与基建
        def add_icon(filepath, x, y, zoom_scale=0.08):
            try:
                img = Image.open(filepath)
                imagebox = OffsetImage(img, zoom=zoom_scale)
                ab = AnnotationBbox(imagebox, (x, y), frameon=False, zorder=6)
                ax.add_artist(ab)
            except Exception as e:
                pass

        if icons:
            # 仓库
            if 0 in pos and 'depot' in icons:
                add_icon(icons['depot'], pos[0][0], pos[0][1], zoom_scale=0.12)
            # 🔴【修复充电站太小】：维持 0.09 的完美比例！
            for s_id in getattr(engine, 'stations', {}).keys():
                if s_id in pos and 'station' in icons:
                    add_icon(icons['station'], pos[s_id][0], pos[s_id][1], zoom_scale=0.09)
            # 车辆最后位置
            if 'history' in results and 'vehicles_snapshot' in results['history']:
                last_snap = results['history']['vehicles_snapshot'][-1]
                for v_id, v_info in last_snap.items():
                    if 'vehicle' in icons:
                        add_icon(icons['vehicle'], v_info['x'], v_info['y'], zoom_scale=0.07)

        # 4. 美化与图例
        ax.set_title(title, color='#F0F2F3', fontsize=18, fontweight='bold', pad=15)
        ax.tick_params(colors='#105186')
        for spine in ax.spines.values(): spine.set_color('#105186')

        # 🔴 【终极优化】：把抢戏的实线网格变成暗蓝色虚线，并压到最底层！
        ax.grid(color='#105186', linestyle='--', linewidth=0.5, alpha=0.5)
        ax.set_axisbelow(True)

        handles, labels = ax.get_legend_handles_labels()
        if handles:
            # 高级半透明图例
            leg = ax.legend(handles, labels, facecolor='#171C1D', edgecolor='#105186',
                            labelcolor='#F0F2F3', loc='center left',
                            bbox_to_anchor=(1.02, 0.5), framealpha=0.8,
                            fontsize=10, borderaxespad=0.0)
            for line in leg.get_lines():
                    line.set_linewidth(3)
        fig.subplots_adjust(left=0.06, right=0.78, top=0.90, bottom=0.08)

        return fig, ax

    def plot_radar_chart(self, results_list: List[Dict], title: str = "Strategy Performance Radar",
                         save_path: str = None):
        """
        绘制多维性能雷达图，用于对比不同策略的性能。

        Args:
            results_list: 结果字典列表，每个字典代表一个策略的结果
            title: 图表标题
            save_path: 保存路径
        """
        import matplotlib.pyplot as plt
        import numpy as np

        categories = ['完成率', '距离成本', '充电成本', '延迟惩罚', '失败率', '能效']
        labels = [r.get('method', r.get('strategy', f'Strategy {i}')) for i, r in enumerate(results_list)]

        fig, ax = plt.subplots(figsize=(10, 8), subplot_kw=dict(polar=True))
        fig.patch.set_facecolor('#171C1D')
        ax.set_facecolor('#1a1f24')

        angles = np.linspace(0, 2 * np.pi, len(categories), endpoint=False).tolist()
        angles += angles[:1]

        colors = ['#00bcd4', '#ff5722', '#8bc34a', '#e91e63', '#9c27b0', '#ff9800']

        for idx, results in enumerate(results_list):
            # 计算各项指标（归一化，越高越好）
            total = max(results.get('total_tasks', 1), 1)
            completed = results.get('completed_tasks', 0)
            failed = results.get('failed_tasks', 0)

            completion_rate = completed / total  * 100
            distance_cost_norm = max(0, 100 - results.get('distance_cost', 0) / 10)
            charging_cost_norm = max(0, 100 - results.get('charging_cost', 0) / 5)
            delay_norm = max(0, 100 - results.get('delay_penalty', 0) / 10)
            failure_rate = failed / total * 100
            failure_norm = max(0, 100 - failure_rate)

            total_dist = max(results.get('total_distance', 1), 1)
            energy = results.get('total_energy_consumed', 0)
            energy_eff = max(0, min(100, (total_dist / max(energy, 0.1)) * 10))

            values = [completion_rate, distance_cost_norm, charging_cost_norm,
                      delay_norm, failure_norm, energy_eff]
            values += values[:1]

            color = colors[idx % len(colors)]
            ax.plot(angles, values, 'o-', linewidth=2, label=labels[idx], color=color)
            ax.fill(angles, values, alpha=0.15, color=color)

        ax.set_xticks(angles[:-1])
        ax.set_xticklabels(categories, color='#e0e0e0', fontsize=11)
        ax.set_ylim(0, 100)
        ax.set_yticks([20, 40, 60, 80, 100])
        ax.set_yticklabels(['20', '40', '60', '80', '100'], color='#888', fontsize=8)
        ax.tick_params(colors='#e0e0e0')

        for spine in ax.spines.values():
            spine.set_edgecolor('#105186')

        ax.legend(loc='upper right', bbox_to_anchor=(1.3, 1.1),
                  facecolor='#171C1D', edgecolor='#105186', labelcolor='#F0F2F3')

        plt.title(title, color='#F0F2F3', fontsize=16, fontweight='bold', pad=20)

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight', facecolor='#171C1D')

        self.figs.append(fig)
        return fig, ax

    def plot_static_result_routes(self, map_data: Dict, result_payload: Dict, title: str = "全域轨迹拓扑图", icons: Dict[str, str] = None):
        """为 GUROBI 这类静态结果生成展示地图，不进入动态动画链路。"""
        fig, ax = plt.subplots(figsize=(10, 8))
        fig.patch.set_facecolor('#092B42')
        ax.set_facecolor('#092B42')

        pos = {int(k): tuple(v) for k, v in map_data.get("node_positions", {}).items()}
        display_projector = DisplayCoordinateProjector.from_map_data(map_data)
        icons = icons or {}

        drawn_pairs = set()
        for edge in map_data.get("edges", []):
            u = int(edge["u"])
            v = int(edge["v"])
            pair = tuple(sorted((u, v)))
            if pair in drawn_pairs or u not in pos or v not in pos:
                continue
            drawn_pairs.add(pair)

            level = edge.get("road_level", "normal")
            if level == "busy":
                color = '#FF6D00'
                width = 1.6
                alpha = 0.38
            elif level == "smooth":
                color = '#00E676'
                width = 0.9
                alpha = 0.22
            else:
                color = '#F0F2F3'
                width = 0.8
                alpha = 0.14
            ax.plot([pos[u][0], pos[v][0]], [pos[u][1], pos[v][1]], color=color, linewidth=width, alpha=alpha, zorder=1)

        for u, v in map_data.get("one_way_edges", []):
            u = int(u)
            v = int(v)
            if u not in pos or v not in pos:
                continue
            ax.annotate(
                "",
                xy=pos[v],
                xytext=pos[u],
                arrowprops=dict(arrowstyle="->", color="#00D2FF", lw=1.8, alpha=0.8),
                zorder=2,
            )

        if 0 in pos:
            self._add_custom_icon(ax, icons.get('depot'), pos[0][0], pos[0][1],
                                  zoom=0.12, fallback_marker='s', fallback_color='#FDB338', fallback_size=240, zorder=6)

        for station_id in map_data.get("station_ids", []):
            sid = int(station_id)
            if sid in pos:
                self._add_custom_icon(ax, icons.get('station'), pos[sid][0], pos[sid][1],
                                      zoom=0.08, fallback_marker='^', fallback_color='#00E676', fallback_size=140, zorder=5)

        colors = ['#00D2FF', '#FDB338', '#00E676', '#B388FF', '#FF3366', '#EEFF41']
        for idx, (_, route) in enumerate(sorted(result_payload.get("vehicle_routes", {}).items(), key=lambda item: int(item[0]))):
            coords = [pos[int(node)] for node in route if int(node) in pos]
            if len(coords) < 2:
                continue
            xs, ys = zip(*coords)
            ax.plot(xs, ys, color=colors[idx % len(colors)], linewidth=2.0, alpha=0.9, zorder=4)

        ax.set_title(title, color='#F0F2F3', fontsize=18, fontweight='bold', pad=15)
        ax.tick_params(colors='#105186')
        for spine in ax.spines.values():
            spine.set_color('#105186')
        ax.grid(color='#105186', linestyle='--', linewidth=0.5, alpha=0.5)
        ax.set_axisbelow(True)

        legend_handles = [
            mpatches.Patch(color='#FF6D00', alpha=0.5, label='繁忙路段'),
            mpatches.Patch(color='#00D2FF', alpha=0.7, label='单行线'),
        ]
        ax.legend(handles=legend_handles, facecolor='#171C1D', edgecolor='#105186',
                  labelcolor='#F0F2F3', loc='upper right', framealpha=0.8)
        return fig, ax

    def plot_result_replay_routes(self, map_data: Dict, result_payload: Dict, title: str = "全域轨迹拓扑图", icons: Dict[str, str] = None):
        """把已导出的 MARL/RL_Agent 结果重画成和动态算法一致的霓虹轨迹图。"""
        plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'SimSun', 'Arial']
        plt.rcParams['axes.unicode_minus'] = False
        fig, ax = plt.subplots(figsize=(12.5, 8))
        fig.patch.set_facecolor('#092B42')
        ax.set_facecolor('#092B42')

        pos = {int(k): tuple(v) for k, v in map_data.get("node_positions", {}).items()}
        display_projector = DisplayCoordinateProjector.from_map_data(map_data)
        icons = icons or {}

        # 1. 底层路网：保留繁忙路段和单行线信息，但不要抢过车辆轨迹。
        drawn_pairs = set()
        for edge in map_data.get("edges", []):
            u = int(edge.get("u"))
            v = int(edge.get("v"))
            if u not in pos or v not in pos:
                continue
            pair = tuple(sorted((u, v)))
            if pair in drawn_pairs:
                continue
            drawn_pairs.add(pair)
            level = edge.get("road_level", "normal")
            if level == "busy":
                color, width, alpha = '#FF6D00', 1.5, 0.34
            elif level == "smooth":
                color, width, alpha = '#00E676', 0.9, 0.20
            else:
                color, width, alpha = '#F0F2F3', 0.8, 0.14
            ax.plot([pos[u][0], pos[v][0]], [pos[u][1], pos[v][1]],
                    color=color, linewidth=width, alpha=alpha, zorder=1)

        for u, v in map_data.get("one_way_edges", []):
            u, v = int(u), int(v)
            if u in pos and v in pos:
                ax.annotate("", xy=pos[v], xytext=pos[u],
                            arrowprops=dict(arrowstyle="->", color="#00D2FF", lw=1.7, alpha=0.8),
                            zorder=2)

        # 2. 用历史快照提取真实行驶轨迹，形成和 Meta/Hyper 类似的发光路径。
        colors = ['#00D2FF', '#FDB338', '#00E676', '#B388FF', '#FF3366', '#EEFF41',
                  '#18FFFF', '#69F0AE', '#FF5252', '#E040FB', '#40C4FF', '#FFAB40']
        snapshots = result_payload.get("history", {}).get("vehicles_snapshot", [])
        trajectories = {}
        for snap in snapshots:
            if not isinstance(snap, dict):
                continue
            for v_id, v_info in snap.items():
                if "x" not in v_info or "y" not in v_info:
                    continue
                trajectories.setdefault(str(v_id), {"x": [], "y": []})
                xs = trajectories[str(v_id)]["x"]
                ys = trajectories[str(v_id)]["y"]
                display_x, display_y = display_projector.project_vehicle(
                    float(v_info["x"]),
                    float(v_info["y"]),
                )
                if not xs or xs[-1] != display_x or ys[-1] != display_y:
                    xs.append(display_x)
                    ys.append(display_y)

        if not trajectories:
            for v_id, route in result_payload.get("vehicle_routes", {}).items():
                coords = [
                    display_projector.project_vehicle(pos[int(node)][0], pos[int(node)][1])
                    for node in route
                    if int(node) in pos
                ]
                if coords:
                    trajectories[str(v_id)] = {
                        "x": [point[0] for point in coords],
                        "y": [point[1] for point in coords],
                    }

        for idx, (v_id, traj) in enumerate(sorted(trajectories.items(), key=lambda item: int(item[0]) if str(item[0]).isdigit() else str(item[0]))):
            if len(traj["x"]) < 2:
                continue
            line_color = colors[idx % len(colors)]
            ax.plot(traj["x"], traj["y"], color=line_color, linewidth=8, alpha=0.08, zorder=2,
                    solid_capstyle='round', solid_joinstyle='round')
            ax.plot(traj["x"], traj["y"], color=line_color, linewidth=3.2, alpha=0.25, zorder=3,
                    solid_capstyle='round', solid_joinstyle='round')
            ax.plot(traj["x"], traj["y"], color=line_color, linewidth=1.35, alpha=0.9, zorder=4,
                    label=f'Fleet V-{v_id}', solid_capstyle='round', solid_joinstyle='round')

        # 3. 任务点：让 RL_Agent 不再像只有路网和车辆，补上完成/失败/待处理的订单层。
        task_styles = {
            "COMPLETED": ("o", "#00E676", "完成任务"),
            "FAILED": ("x", "#FF3333", "失败任务"),
            "PENDING": ("D", "#FF9900", "待处理任务"),
            "ASSIGNED": ("^", "#00D2FF", "已分配任务"),
            "IN_PROGRESS": ("^", "#00D2FF", "执行中任务"),
        }
        used_task_labels = set()
        for task in result_payload.get("task_results", []):
            node_id = int(task.get("location_node", -1))
            coords = task.get("location_coords")
            if coords and len(coords) >= 2:
                task_x, task_y = float(coords[0]), float(coords[1])
            elif node_id in pos:
                task_x, task_y = pos[node_id][0], pos[node_id][1]
            else:
                continue
            task_x, task_y = display_projector.snap_task_to_roadside(
                task_x,
                task_y,
                task.get("task_id", node_id),
            )
            status = str(task.get("status", "PENDING")).upper()
            marker, color, label = task_styles.get(status, task_styles["PENDING"])
            show_label = label not in used_task_labels
            used_task_labels.add(label)
            if marker == "x":
                ax.scatter(task_x, task_y, marker=marker, s=58, color=color,
                           linewidths=1.7, alpha=0.95, zorder=6,
                           label=label if show_label else None)
            else:
                ax.scatter(task_x, task_y, marker=marker, s=38, color=color,
                           edgecolors="#171C1D", linewidths=0.8, alpha=0.86, zorder=5,
                           label=label if show_label else None)

        # 4. 仓库、充电站和车辆末端贴图。
        if 0 in pos:
            self._add_custom_icon(ax, icons.get('depot'), pos[0][0], pos[0][1],
                                  zoom=0.09, fallback_marker='s', fallback_color='#FDB338', fallback_size=180, zorder=7)

        for station_id in map_data.get("station_ids", []):
            sid = int(station_id)
            if sid in pos:
                self._add_custom_icon(ax, icons.get('station'), pos[sid][0], pos[sid][1],
                                      zoom=0.065, fallback_marker='^', fallback_color='#00E676', fallback_size=95, zorder=6)

        if snapshots:
            last_snap = snapshots[-1]
            if isinstance(last_snap, dict):
                for _, v_info in last_snap.items():
                    if "x" in v_info and "y" in v_info:
                        display_x, display_y = display_projector.project_vehicle(
                            float(v_info["x"]),
                            float(v_info["y"]),
                        )
                        self._add_custom_icon(ax, icons.get('vehicle'), display_x, display_y,
                                              zoom=0.052, fallback_marker='>', fallback_color='#FDB338', fallback_size=90, zorder=8)

        ax.set_title(title, color='#F0F2F3', fontsize=18, fontweight='bold', pad=15)
        if pos:
            xs = [point[0] for point in pos.values()]
            ys = [point[1] for point in pos.values()]
            ax.set_xlim(min(xs) - 4, max(xs) + 4)
            ax.set_ylim(min(ys) - 4, max(ys) + 4)
            ax.set_aspect('equal', adjustable='box')
        ax.tick_params(colors='#105186')
        for spine in ax.spines.values():
            spine.set_color('#105186')
        ax.grid(color='#105186', linestyle='--', linewidth=0.5, alpha=0.5)
        ax.set_axisbelow(True)

        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax.legend(handles, labels, facecolor='#171C1D', edgecolor='#105186',
                      labelcolor='#F0F2F3', loc='center left', bbox_to_anchor=(1.02, 0.5),
                      framealpha=0.8, fontsize=10, borderaxespad=0.0)
        fig.subplots_adjust(left=0.06, right=0.78, top=0.90, bottom=0.08)
        return fig, ax

    def show_all(self):
        plt.show()

    def close_all(self):
        plt.close('all')

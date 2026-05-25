import sys
import os
import json
import matplotlib.pyplot as plt
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# 小白说明：
# Gurobi 静态模块放在 output/model_static3 里，不在项目根目录。
# 这里把 output 加入导入路径，这样换电脑或下载完整项目后也能从 gui_main.py 正常导入。
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
if OUTPUT_DIR not in sys.path:
    sys.path.insert(0, OUTPUT_DIR)

from PyQt5.QtWebEngineWidgets import QWebEngineSettings, QWebEngineView
from PyQt5.QtCore import QUrl
from visualization.dynamic_visualizer import DynamicCityVisualizer
from PyQt5.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QTextBrowser
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas

# 导入你刚刚生成的 UI 类
from ui_main import Ui_MainWindow
# 导入你的仿真引擎和画图工具
from simulation.engine import SimulationEngine
from visualization.plotter import SimulationPlotter
from integration_common import resolve_animation_path, resolve_fixed_map_path, resolve_result_path, resolve_runtime_path
from model_static3.export_gurobi_results import run_gurobi
from path_utils import get_resource_path


class FleetDashboard(QMainWindow, Ui_MainWindow):
    def __init__(self):
        super().__init__()
        self.setupUi(self)  # 初始化界面

        # ========================================================
        # 🌟 强行接管下拉框：在这里统一定义我们大作业所有的动态算法！
        # ========================================================
        self.combo_strategy.clear() # 先清空原来在 Designer 里随便写的
        self.combo_strategy.addItems([
            "NEAREST",           # 你的基础规则 1
            "MAX_WEIGHT",        # 你的基础规则 2
            "REGRET",            # 你的基础规则 3 (遗憾值插入)
            "RL_Agent",          # 队友1：强化学习
            "Meta_Heuristic",    # 队友2：元启发式
            "Hyper_Heuristic",   # 队友2：超启发式动态统帅
            "GUROBI"             # 静态标尺结果页
        ])

        # 绑定按钮点击事件到我们的运行函数
        self.btn_run.clicked.connect(self.run_simulation)
        # ... 后面的代码保持不变 ...

        # 初始化画图引擎和高级图标
        self.plotter = SimulationPlotter()
        self.my_icons = {
            'depot': 'visualization/warehouse.png',
            'station': 'visualization/charging.png',
            'vehicle': 'visualization/van.png'
        }
        # 在 self.log_msg("✅ 系统初始化完成...") 上面加上：
        self.progress_bar.setVisible(False)
        # 设置范围为0-0，就会变成左右来回滚动的加载动画
        self.progress_bar.setRange(0, 0)
        self.spin_weight.setMaximum(500)
        self.gurobi_result_view = None
        self.rl_recommended_params = {
            "small": {"num_vehicles": 5, "battery": 80, "weight": 260},
            "medium": {"num_vehicles": 10, "battery": 80, "weight": 260},
            "large": {"num_vehicles": 16, "battery": 80, "weight": 260},
        }

        self.log_msg("✅ 系统初始化完成，随时可以开始仿真！")

    def log_msg(self, msg):
        """在左下角的日志框打印信息"""
        self.text_log.append(msg)
        # 强制刷新界面，防止程序卡死
        QApplication.processEvents()

    def embed_figure(self, fig, target_widget):
        """核心魔法：把 matplotlib 的图表完美塞进界面的坑位里"""
        # 1. 确保坑位里有布局管理器 (如果你在 Designer 里设置了水平布局，这里就不会报错)
        if not target_widget.layout():
            target_widget.setLayout(QVBoxLayout())

        # 2. 清空坑位里旧的图表（如果有的话）
        while target_widget.layout().count():
            item = target_widget.layout().takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        # 3. 把新生成的图表转成 PyQt 控件，并塞进坑位
        canvas = FigureCanvas(fig)
        target_widget.layout().addWidget(canvas)
        canvas.draw()

    def _ensure_gurobi_tab(self):
        if self.gurobi_result_view is not None:
            return
        self.gurobi_result_view = QTextBrowser()
        self.gurobi_result_view.setOpenExternalLinks(False)
        self.tabWidget.addTab(self.gurobi_result_view, "▶ GUROBI结果页")

    def _configure_web_view(self, web_view):
        settings = web_view.settings()
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)

    def _ensure_dynamic_tab(self):
        if hasattr(self, 'web_view'):
            return
        self.web_view = QWebEngineView()
        self._configure_web_view(self.web_view)
        self.tabWidget.addTab(self.web_view, "▶ 动态推演动画")

    def _ensure_status_tab(self):
        if hasattr(self, 'status_web_view'):
            return
        self.status_web_view = QWebEngineView()
        self._configure_web_view(self.status_web_view)
        self.tabWidget.addTab(self.status_web_view, "▶ 路况与电价")

    def _load_json(self, path):
        with open(resolve_runtime_path(path), "r", encoding="utf-8") as f:
            return json.load(f)

    def _build_gurobi_result_page(self, result_payload, scale):
        map_path = result_payload.get("map_path", resolve_fixed_map_path(scale))
        map_data = self._load_json(map_path)
        station_details = map_data.get("station_details", {})
        one_way_edges = map_data.get("one_way_edges", [])
        busy_edges = [
            (edge.get("u"), edge.get("v"))
            for edge in map_data.get("edges", [])
            if edge.get("road_level") == "busy"
        ]

        station_lines = []
        for node_id in sorted(station_details, key=lambda item: int(item)):
            detail = station_details[node_id]
            if detail.get("type") == "RS":
                station_lines.append(
                    f"<li>RS-{node_id} | {detail.get('num_slots', 0)} 槽 | "
                    f"充电速率 {detail.get('charging_rate', 0):.2f} kWh/min | "
                    f"基础电价 {detail.get('base_cost', 0):.3f} 元/kWh</li>"
                )
            else:
                station_lines.append(
                    f"<li>BSS-{node_id} | 换电时间 {detail.get('swap_time', 0):.1f} min | "
                    f"换电费 {detail.get('swap_cost', 0):.1f} 元</li>"
                )

        route_lines = []
        for vehicle_id, route in sorted(result_payload.get("vehicle_routes", {}).items(), key=lambda item: int(item[0])):
            route_lines.append(f"<li>车辆 {vehicle_id}: {' -> '.join(str(node) for node in route)}</li>")

        return f"""
        <div style="font-family:Microsoft YaHei; color:#F0F2F3; background:#092B42; padding:8px;">
          <h2 style="color:#FDB338; margin-bottom:6px;">GUROBI 静态求解展示页</h2>
          <p><b>规模:</b> {scale}</p>
          <p><b>求解状态:</b> {result_payload.get('solve_status', 'Unknown')}</p>
          <p><b>目标值:</b> {result_payload.get('objective_value', 0):.2f}</p>
          <p><b>完成率:</b> {result_payload.get('completion_rate', 0):.2f}%</p>
          <p><b>总里程/总成本:</b> {result_payload.get('total_distance', 0):.2f}</p>
          <p><b>运行时间:</b> {result_payload.get('runtime', 0):.2f}s</p>
          <hr style="border:0;border-top:1px solid #105186;">
          <h3 style="color:#00D2FF;">路网说明</h3>
          <p><b>繁忙路段数:</b> {len(busy_edges)} | <b>单行线数:</b> {len(one_way_edges)}</p>
          <p><b>单行线列表:</b> {one_way_edges if one_way_edges else '无'}</p>
          <hr style="border:0;border-top:1px solid #105186;">
          <h3 style="color:#00D2FF;">充电站/换电站信息</h3>
          <ul>{''.join(station_lines) if station_lines else '<li>暂无站点数据</li>'}</ul>
          <hr style="border:0;border-top:1px solid #105186;">
          <h3 style="color:#00D2FF;">车辆求解路径</h3>
          <ul>{''.join(route_lines) if route_lines else '<li>暂无路径结果</li>'}</ul>
        </div>
        """

    def run_simulation(self):
        self.btn_run.setEnabled(False)  # 运行期间禁用按钮防误触
        self.progress_bar.setVisible(True)  # <--- 开始运行时：显示进度条
        self.log_msg("\n" + "=" * 30)
        self.log_msg("🚀 正在读取参数...")

        # 1. 获取界面上的参数
        scale = self.combo_scale.currentText()
        strategy = self.combo_strategy.currentText()

        # [核心修复] 读取你自己在界面上输入的真实数字！
        custom_vehicles = self.spin_vehicles.value()  # 获取车辆数
        custom_battery = self.spin_battery.value()  # 获取电量上限
        custom_weight = self.spin_weight.value()

        self.log_msg(f"▶ 策略: {strategy} | 规模: {scale} | 车辆数: {custom_vehicles}")

        # 2. 运行底层仿真算法
        try:
            if strategy == "GUROBI":
                self.log_msg("📦 正在读取 Gurobi 静态求解结果...")
                result_path = resolve_result_path("GUROBI", scale)
                if not os.path.exists(result_path):
                    self.log_msg("🧠 未检测到 Gurobi 结果，正在尝试导出...")
                    try:
                        run_gurobi(scale)
                    except RuntimeError as gurobi_error:
                        self.log_msg(f"⚠️ Gurobi 当前不可用: {gurobi_error}")
                        self.log_msg("ℹ️ 当前 rl_lab 环境缺少 gurobipy，所以 Gurobi 页暂时无法生成。")
                        self.log_msg("ℹ️ 这不会影响其他动态策略的地图、指标和动画演示。")
                        return

                result_payload = self._load_json(result_path)
                map_path = result_payload.get("map_path", resolve_fixed_map_path(scale))
                map_data = self._load_json(map_path)
                fig_map, _ = self.plotter.plot_result_replay_routes(
                    map_data=map_data,
                    result_payload=result_payload,
                    title=f"全域轨迹拓扑图 - {strategy}",
                    icons=self.my_icons
                )
                self.embed_figure(fig_map, self.canvas_map)

                result_payload["strategy"] = strategy
                fig_dashboard, _ = self.plotter.plot_performance_dashboard(
                    main_result=result_payload,
                    baseline_results=[],
                    title="Gurobi 静态求解全域结果总览"
                )
                self.embed_figure(fig_dashboard, self.canvas_radar)

                self._ensure_gurobi_tab()
                self.gurobi_result_view.setHtml(self._build_gurobi_result_page(result_payload, scale))
                status_html_path = get_resource_path(os.path.join("output", f"gurobi_status_panel_{scale}.html"), __file__)
                DynamicCityVisualizer.render_status_panel_from_result(
                    result_payload=result_payload,
                    map_data=map_data,
                    save_path=status_html_path,
                    strategy_name=strategy,
                )
                self._ensure_status_tab()
                self.status_web_view.load(QUrl.fromLocalFile(status_html_path))
                self.tabWidget.setCurrentWidget(self.gurobi_result_view)
                self.log_msg(f"🏁 Gurobi 结果页已更新！目标值: {result_payload.get('objective_value', 0):.2f}")
                return

            import config
            scale_config = config.SCALES.get(scale, config.SCALES['medium'])

            if strategy == "RL_Agent":
                self.log_msg("🧠 RL_Agent 已接入与其他策略相同的动态动画链路。")
                self.log_msg("ℹ️ 说明：RL_Agent/MARL 更建议按 small / medium / large 三种规模默认参数运行。")
                recommended = self.rl_recommended_params.get(scale, self.rl_recommended_params["medium"])
                self.log_msg(
                    f"ℹ️ 来自大作业物流车队的推荐参数：车辆数 {recommended['num_vehicles']} | "
                    f"电量上限 {recommended['battery']} | 载重上限 {recommended['weight']}"
                )
                result_path = resolve_result_path("MARL-PPO", scale)
                animation_path = resolve_animation_path("MARL-PPO", scale)
                if not os.path.exists(result_path) or not os.path.exists(animation_path):
                    self.log_msg("⚠️ 当前未检测到 RL_Agent 对应的 MARL 导出结果或动画文件。")
                    self.log_msg("ℹ️ 请先运行：python \"大作业物流车队\\export_integrated_results.py\" --scales small medium large --methods MARL-PPO --force-maps")
                    return

                result_payload = self._load_json(result_path)
                map_path = result_payload.get("map_path", resolve_fixed_map_path(scale))
                map_data = self._load_json(map_path)
                fig_map, _ = self.plotter.plot_result_replay_routes(
                    map_data=map_data,
                    result_payload=result_payload,
                    title=f"全域轨迹拓扑图 - {strategy}",
                    icons=self.my_icons
                )
                self.embed_figure(fig_map, self.canvas_map)

                result_payload["strategy"] = strategy
                fig_dashboard, _ = self.plotter.plot_performance_dashboard(
                    main_result=result_payload,
                    baseline_results=[],
                    title="全息态势感知中心 - RL_Agent 决策剖析大屏"
                )
                self.embed_figure(fig_dashboard, self.canvas_radar)

                self._ensure_dynamic_tab()
                self.log_msg("🎞️ 正在按统一风格重建 RL_Agent 动态推演动画...")
                unified_animation_path = get_resource_path(os.path.join("output", f"rl_agent_dynamic_{scale}.html"), __file__)
                try:
                    DynamicCityVisualizer.render_dynamic_report_from_result(
                        result_payload=result_payload,
                        map_data=map_data,
                        save_path=unified_animation_path,
                        strategy_name=strategy,
                    )
                    animation_to_load = unified_animation_path
                except Exception as exc:
                    self.log_msg(f"⚠️ 统一风格动画重建失败，回退到原始 MARL 动画: {exc}")
                    animation_to_load = animation_path
                status_html_path = get_resource_path(os.path.join("output", f"rl_agent_status_panel_{scale}.html"), __file__)
                DynamicCityVisualizer.render_status_panel_from_result(
                    result_payload=result_payload,
                    map_data=map_data,
                    save_path=status_html_path,
                    strategy_name=strategy,
                )
                self._ensure_status_tab()
                self.web_view.load(QUrl.fromLocalFile(animation_to_load))
                self.status_web_view.load(QUrl.fromLocalFile(status_html_path))
                self.tabWidget.setCurrentWidget(self.web_view)
                self.log_msg(f"🏆 RL_Agent 演示已装载完成！当前读取固定规模结果: {scale}")
                return

            engine = SimulationEngine(
                num_vehicles=custom_vehicles,  # <--- 使用你输入的真实车辆数！
                num_stations=scale_config['num_stations'],
                duration=scale_config['duration'],
                random_seed=config.RANDOM_SEED,
                map_path=resolve_fixed_map_path(scale)
            )
            # 如果你们底层支持修改电量上限，可以在 vehicle 初始化时传入 custom_battery
            results = engine.run(strategy=strategy, verbose=False)

            # 3. 渲染深蓝工业风轨迹图 (带贴图版)，并嵌进坑位
            fig_map, ax_map = self.plotter.plot_industrial_routes(
                engine=engine,
                results=results,
                title=f"全域轨迹拓扑图 - {strategy}",
                icons=self.my_icons  # <--- 必须加上这一行，把你的贴图字典传进去！
            )
            self.embed_figure(fig_map, self.canvas_map)

            # 4. 【高阶操作】后台静默运行一个 Baseline 策略用于对比
            self.log_msg("🤖 正在后台静默演算竞争策略以生成对比沙盘...")
            baseline_results = []
            try:
                import config
                # 另起一个 Engine，强制使用相同的种子和参数，跑一个不同的策略
                engine_bg = SimulationEngine(
                    num_vehicles=custom_vehicles,
                    num_stations=scale_config['num_stations'],
                    duration=scale_config['duration'],
                    random_seed=config.RANDOM_SEED,  # 相同种子保证订单完全一致！
                    map_path=resolve_fixed_map_path(scale)
                )
                # 智能切换对手：如果主策略是 NEAREST，后台就跑 MAX_WEIGHT；如果是别的，后台就跑 NEAREST
                bg_strategy = 'MAX_WEIGHT' if strategy == 'NEAREST' else 'NEAREST'
                res_bg = engine_bg.run(strategy=bg_strategy, verbose=False)
                res_bg['strategy'] = bg_strategy
                baseline_results.append(res_bg)
            except Exception as e:
                self.log_msg(f"⚠️ 后台对比运算跳过: {e}")

            # 5. 渲染 1x2 双联数据中台大屏，并嵌进 canvas_radar 坑位
            results['strategy'] = strategy
            fig_dashboard, axes_dashboard = self.plotter.plot_performance_dashboard(
                main_result=results,
                baseline_results=baseline_results,
                title="全息态势感知中心 - 决策剖析大屏"
            )
            self.embed_figure(fig_dashboard, self.canvas_radar)



            # --- 【第1步新增代码：生成动态HTML并嵌入】 ---
            self.log_msg("🎞️ 正在生成动态推演动画...")
            viz = DynamicCityVisualizer(engine, results)
            html_path = get_resource_path(os.path.join("output", "dynamic_dashboard.html"), __file__)
            viz.render_dynamic_report(html_path)
            status_html_path = get_resource_path(os.path.join("output", f"dynamic_status_panel_{strategy}_{scale}.html"), __file__)
            viz.render_status_panel(status_html_path)

            # 动态创建一个内置浏览器窗口并加载网页
            self._ensure_dynamic_tab()
            self._ensure_status_tab()

                # 让内置浏览器加载刚刚生成的 HTML 文件
            self.web_view.load(QUrl.fromLocalFile(html_path))
            self.status_web_view.load(QUrl.fromLocalFile(status_html_path))
            # ---------------------------------------------

            self.log_msg(f"🏆 仿真大功告成！总收益分: {results.get('total_cost', 0):.2f}")

            self.log_msg(f"🏆 仿真大功告成！总收益分: {results.get('total_cost', 0):.2f}")

        except Exception as e:
            self.log_msg(f"❌ 运行报错了: {str(e)}")

        finally:
            self.btn_run.setEnabled(True)  # 恢复按钮
            self.progress_bar.setVisible(False)  # <--- 运行结束：隐藏进度条


if __name__ == "__main__":
    from PyQt5 import QtCore  # 确保引入了 QtCore

    # 【核心修复：开启高分屏自动缩放，消灭蚂蚁字！】
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling)
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps)

    app = QApplication(sys.argv)

    # 你的专属工业级深蓝配色 QSS 样式表
    custom_style = """
    /* 1. 主窗口：使用 Color 01 (深蓝) 铺底，奠定科技感基调 */
    QMainWindow {
        background-color: #092B42; 
    }

    /* 2. 所有文本标签：使用 Color 03 (冷白)，在深色背景上保证绝对清晰 */
    QLabel {
        color: #F0F2F3; 
        font-weight: bold;
        font-family: 'Segoe UI', 'Microsoft YaHei';
        font-size: 13px;
    }

    /* 3. 核心大按钮：使用 Color 04 (亮橙黄) 作为全场视觉焦点，文字用 Color 05 (深黑灰) 压住阵脚 */
    QPushButton {
        background-color: #FDB338; 
        color: #171C1D; 
        font-weight: bold;
        border-radius: 6px; 
        padding: 10px;
        font-size: 15px;
        border: none;
    }
    QPushButton:hover {
        background-color: #ffc45c; /* 鼠标悬浮时稍微提亮，增加交互感 */
    }
    QPushButton:disabled {
        background-color: #105186; /* 运行中按钮变灰/变暗蓝，防止误触 */
        color: #F0F2F3;
    }

    /* 4. 输入框与下拉菜单：背景用 Color 02 (中蓝) 区分层级，边框用 Color 04 (亮橙黄) 微微勾勒 */
    QComboBox, QSpinBox {
        background-color: #105186; 
        color: #F0F2F3; 
        border-radius: 4px;
        padding: 5px;
        font-weight: bold;
    }

    /* 5. 日志控制台：使用 Color 05 (深黑灰)，打造真正的极客黑客感 */
    QTextBrowser {
        background-color: #171C1D; 
        color: #F0F2F3; 
        border: 2px solid #105186; 
        border-radius: 6px;
        font-family: Consolas, monospace;
        padding: 8px;
    }

    /* 6. 右侧 Tab 标签页精美化定制 */
    QTabWidget::pane {
        border: 2px solid #105186; /* 边框用中蓝 */
        background-color: #092B42; /* 内容区融入主背景 */
        border-radius: 4px;
    }
    QTabBar::tab {
        background-color: #171C1D; /* 未选中的标签用深灰，降低存在感 */
        color: #F0F2F3; 
        padding: 8px 15px;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
        font-weight: bold;
    }
    QTabBar::tab:selected {
        background-color: #105186; /* 选中的标签亮起中蓝 */
        color: #FDB338; /* 选中的文字用亮橙黄，绝对醒目 */
        border-bottom: 2px solid #FDB338; /* 底部加一条橙色高亮线 */
    }

    /* 7. 进度条 (如果你按上一步加上了的话) */
    QProgressBar {
        border: 1px solid #105186;
        border-radius: 4px;
        background-color: #171C1D;
        text-align: center;
        color: #F0F2F3;
    }
    QProgressBar::chunk {
        background-color: #FDB338; /* 加载条本身用亮橙黄 */
        width: 20px;
    }
    """
    app.setStyleSheet(custom_style)

    window = FleetDashboard()
    window.show()
    sys.exit(app.exec_())

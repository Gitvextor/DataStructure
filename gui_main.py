import sys
import os
import json
import shutil
import tempfile
import time
import matplotlib.pyplot as plt

os.environ.setdefault("QT_OPENGL", "software")
os.environ.setdefault("QT_ANGLE_PLATFORM", "warp")

_PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_VENV_DIR = os.path.join(_PROJECT_DIR, ".venv")
_VENV_QT_PLUGIN_DIR = os.path.join(
    _PROJECT_DIR,
    ".venv",
    "Lib",
    "site-packages",
    "PyQt5",
    "Qt5",
    "plugins",
)
if os.path.normcase(sys.prefix).startswith(os.path.normcase(_PROJECT_VENV_DIR)) and os.path.exists(_VENV_QT_PLUGIN_DIR):
    os.environ.setdefault("QT_PLUGIN_PATH", _VENV_QT_PLUGIN_DIR)
    os.environ.setdefault(
        "QT_QPA_PLATFORM_PLUGIN_PATH",
        os.path.join(_VENV_QT_PLUGIN_DIR, "platforms"),
    )


def _prepare_qtwebengine_ascii_runtime():
    qt_root = os.path.join(sys.prefix, "Lib", "site-packages", "PyQt5", "Qt5")
    resources_src = os.path.join(qt_root, "resources")
    locales_src = os.path.join(qt_root, "translations", "qtwebengine_locales")
    process_path = os.path.join(qt_root, "bin", "QtWebEngineProcess.exe")
    if not os.path.exists(resources_src) or not os.path.exists(locales_src):
        return

    runtime_root = os.path.join(tempfile.gettempdir(), "ds_qtwebengine_runtime")
    resources_dst = os.path.join(runtime_root, "resources")
    locales_dst = os.path.join(runtime_root, "qtwebengine_locales")
    os.makedirs(runtime_root, exist_ok=True)

    if not os.path.exists(os.path.join(resources_dst, "icudtl.dat")):
        shutil.copytree(resources_src, resources_dst, dirs_exist_ok=True)
    if not os.path.exists(os.path.join(locales_dst, "en-US.pak")):
        shutil.copytree(locales_src, locales_dst, dirs_exist_ok=True)

    os.environ.setdefault("QTWEBENGINE_RESOURCES_PATH", resources_dst)
    os.environ.setdefault("QTWEBENGINE_LOCALES_PATH", locales_dst)
    os.environ.setdefault(
        "QTWEBENGINE_CHROMIUM_FLAGS",
        f"--disable-gpu --no-sandbox --resources-dir-path={resources_dst} "
        f"--locales-dir-path={locales_dst} --icu-data-file-path={os.path.join(resources_dst, 'icudtl.dat')}",
    )
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    if os.path.exists(process_path):
        os.environ.setdefault("QTWEBENGINEPROCESS_PATH", process_path)


_prepare_qtwebengine_ascii_runtime()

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

try:
    from PyQt5.QtWebEngineWidgets import QWebEngineSettings, QWebEngineView
except Exception as exc:
    QWebEngineSettings = None
    QWebEngineView = None
    _WEBENGINE_IMPORT_ERROR = exc
else:
    _WEBENGINE_IMPORT_ERROR = None
from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices
from visualization.dynamic_visualizer import DynamicCityVisualizer
from PyQt5.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QTextBrowser, QLabel, QComboBox
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas

# 导入你刚刚生成的 UI 类
from ui_main import Ui_MainWindow
# 导入你的仿真引擎和画图工具
from simulation.engine import SimulationEngine
from visualization.plotter import SimulationPlotter
from integration_common import resolve_animation_path, resolve_fixed_map_path, resolve_result_path, resolve_runtime_path
from scenario_manager import (
    ensure_scenario,
    is_same_comparison_context,
    load_scenario,
    resolve_dynamic_scenario_result_path,
    resolve_gurobi_scenario_result_path,
)
try:
    from model_static3.export_gurobi_results import run_gurobi
except Exception as exc:
    _GUROBI_IMPORT_ERROR = exc

    def run_gurobi(scale):
        raise RuntimeError(f"Gurobi exporter is not available: {_GUROBI_IMPORT_ERROR}")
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
        self.run_sequence = 0

        self._initialize_scenario_controls()
        self._initialize_visual_tabs()
        self.log_msg(f"🐍 当前 Python: {sys.executable}")
        if self._webengine_runtime_available():
            self.log_msg("✅ QtWebEngine 运行组件已就绪，仿真后可嵌入动态动画页。")
        else:
            self.log_msg("⚠️ 当前路径或环境不适合内嵌 QtWebEngine，动态页将自动用系统浏览器打开，避免闪退。")
        self.log_msg("✅ 系统初始化完成，随时可以开始仿真！")

    def _initialize_scenario_controls(self):
        self.label_scenario = QLabel("Gurobi对比场景", self.centralwidget)
        self.combo_scenario = QComboBox(self.centralwidget)
        self.combo_scenario.addItem("普通随机仿真", "")
        self.combo_scenario.addItem("标准对比场景", "standard")
        self.combo_scenario.addItem("轻量对比场景", "light")
        insert_index = max(0, self.verticalLayout.indexOf(self.btn_run))
        self.verticalLayout.insertWidget(insert_index, self.label_scenario)
        self.verticalLayout.insertWidget(insert_index + 1, self.combo_scenario)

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

    def _set_analysis_tab_title(self, title):
        index = self.tabWidget.indexOf(self.tab_2)
        if index >= 0:
            self.tabWidget.setTabText(index, title)

    def _render_analysis_dashboard(self, results, baseline_results=None, comparison_title="", score_title="策略评分分析"):
        baseline_results = baseline_results or []
        if baseline_results:
            self._set_analysis_tab_title("策略对比分析")
            fig_dashboard, axes_dashboard = self.plotter.plot_performance_dashboard(
                main_result=results,
                baseline_results=baseline_results,
                title=comparison_title or "策略对比分析"
            )
        else:
            self._set_analysis_tab_title("策略评分分析")
            fig_dashboard, axes_dashboard = self.plotter.plot_strategy_score_dashboard(
                result=results,
                title=score_title
            )
        self.embed_figure(fig_dashboard, self.canvas_radar)
        return fig_dashboard, axes_dashboard

    def _ensure_gurobi_tab(self):
        if self.gurobi_result_view is not None:
            return
        self.gurobi_result_view = QTextBrowser()
        self.gurobi_result_view.setOpenExternalLinks(False)
        self.tabWidget.addTab(self.gurobi_result_view, "▶ GUROBI结果页")

    def _configure_web_view(self, web_view):
        if QWebEngineSettings is None:
            return
        settings = web_view.settings()
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)

    def _load_json(self, path):
        with open(resolve_runtime_path(path), "r", encoding="utf-8") as f:
            return json.load(f)

    def _normalize_gurobi_result_for_dashboard(self, payload):
        import config

        normalized = dict(payload)
        normalized["strategy"] = "GUROBI 静态最优(默认参数)"

        delay_penalty = normalized.get("delay_penalty", normalized.get("delay_cost", 0.0))
        charging_cost = normalized.get("charging_cost", 0.0)
        failure_penalty = normalized.get("failure_penalty")
        if failure_penalty is None:
            failure_penalty = normalized.get("failed_tasks", 0) * getattr(config, "FAILURE_PENALTY", 500.0)
        distance_cost = normalized.get("distance_cost")
        if distance_cost is None:
            distance_cost = normalized.get("total_distance")
        if distance_cost is None:
            distance_cost = max(
                0.0,
                normalized.get("total_cost", 0.0) - delay_penalty - charging_cost - failure_penalty,
            )

        normalized["delay_penalty"] = delay_penalty
        normalized["charging_cost"] = charging_cost
        normalized["failure_penalty"] = failure_penalty
        normalized["distance_cost"] = distance_cost
        normalized["total_cost"] = distance_cost + charging_cost + delay_penalty + failure_penalty
        return normalized

    def _selected_scenario_suite(self):
        if not hasattr(self, "combo_scenario"):
            return ""
        return self.combo_scenario.currentData() or ""

    def _prepare_selected_scenario(self, scale, custom_vehicles, custom_battery, custom_weight):
        suite = self._selected_scenario_suite()
        if not suite:
            return None, None
        scenario_path = ensure_scenario(
            scale,
            suite,
            custom_battery,
            max_capacity=custom_weight,
            num_vehicles=custom_vehicles,
        )
        scenario_payload = load_scenario(scenario_path)
        self.log_msg(
            f"📌 已启用{self.combo_scenario.currentText()}: "
            f"{scenario_payload.get('scenario_id')} | 任务数={scenario_payload.get('task_count')}"
        )
        return scenario_path, scenario_payload

    def _load_gurobi_baseline(self, scale, custom_vehicles=None, custom_battery=None, custom_weight=None, scenario_payload=None):
        import config

        if not scenario_payload:
            return []

        if scenario_payload:
            result_path = resolve_gurobi_scenario_result_path(scenario_payload.get("scenario_id", ""))
            if not os.path.exists(result_path):
                self.log_msg(
                    "⚠️ 当前场景暂无 Gurobi 基准结果，雷达图只显示当前动态策略。"
                )
                self.log_msg(f"   期望文件: {result_path}")
                return []
            try:
                payload = self._load_json(result_path)
                if not is_same_comparison_context(payload, scenario_payload):
                    self.log_msg("⚠️ Gurobi 结果与当前 scenario 元数据不一致，已拒绝加入对比图。")
                    self.log_msg(
                        f"   当前 scenario={scenario_payload.get('scenario_id')} | "
                        f"Gurobi result={payload.get('scenario_id')}"
                    )
                    return []
                baseline = self._normalize_gurobi_result_for_dashboard(payload)
                baseline["strategy"] = "GUROBI 静态最优"
                self.log_msg(
                    "📊 场景 Gurobi基准指标: "
                    f"总成本={baseline.get('total_cost', 0):.2f}, "
                    f"距离={baseline.get('distance_cost', 0):.2f}, "
                    f"补能={baseline.get('charging_cost', 0):.2f}, "
                    f"延误={baseline.get('delay_penalty', 0):.2f}, "
                    f"未完成/死单={baseline.get('failure_penalty', 0):.2f}"
                )
                return [baseline]
            except Exception as exc:
                self.log_msg(f"⚠️ 场景 Gurobi 结果读取失败，雷达图只显示当前策略: {exc}")
                return []

        scale_config = config.SCALES.get(scale, {})
        default_vehicles = scale_config.get("num_vehicles")
        default_battery = getattr(config, "DEFAULT_MAX_BATTERY", None)
        default_capacity = getattr(config, "DEFAULT_MAX_CAPACITY", None)
        has_custom_context = all(
            value is not None
            for value in (custom_vehicles, custom_battery, custom_weight, default_vehicles, default_battery, default_capacity)
        )
        if has_custom_context:
            matches_static_defaults = (
                int(custom_vehicles) == int(default_vehicles)
                and float(custom_battery) == float(default_battery)
                and float(custom_weight) == float(default_capacity)
            )
            if not matches_static_defaults:
                self.log_msg(
                    "⚠️ Gurobi 静态基准未显示：当前车辆/电量/载重参数与预生成 Gurobi 默认参数不一致。"
                )
                self.log_msg(
                    f"   当前输入=({custom_vehicles}, {custom_battery}, {custom_weight}) | "
                    f"Gurobi默认=({default_vehicles}, {default_battery:g}, {default_capacity:g})"
                )
                return []

        result_path = resolve_result_path("GUROBI", scale)
        if not os.path.exists(result_path):
            self.log_msg("ℹ️ 未检测到同规模 Gurobi 结果，正在尝试生成静态基准...")
            try:
                run_gurobi(scale)
            except Exception as exc:
                self.log_msg(f"⚠️ Gurobi 基准暂不可用，雷达图将只显示当前策略: {exc}")
                return []

        if not os.path.exists(result_path):
            self.log_msg("⚠️ Gurobi 结果文件仍不存在，雷达图将暂不显示 Gurobi 基准线。")
            return []

        try:
            payload = self._load_json(result_path)
            baseline = self._normalize_gurobi_result_for_dashboard(payload)
            self.log_msg(
                "📌 Gurobi基准指标: "
                f"总成本={baseline.get('total_cost', 0):.2f}, "
                f"距离={baseline.get('distance_cost', 0):.2f}, "
                f"补能={baseline.get('charging_cost', 0):.2f}, "
                f"延误={baseline.get('delay_penalty', 0):.2f}, "
                f"未完成/死单={baseline.get('failure_penalty', 0):.2f}"
            )
            return [baseline]
        except Exception as exc:
            self.log_msg(f"⚠️ Gurobi 结果读取失败，雷达图将只显示当前策略: {exc}")
            return []

    def _webengine_runtime_available(self):
        if QWebEngineView is None:
            return False
        candidates = [
            os.path.join(sys.prefix, "Lib", "site-packages", "PyQt5", "Qt5", "bin", "QtWebEngineProcess.exe"),
            os.path.join(sys.prefix, "Library", "bin", "QtWebEngineProcess.exe"),
        ]
        for path in candidates:
            if os.path.exists(path):
                os.environ.setdefault("QTWEBENGINEPROCESS_PATH", path)
                return True
        return False

    def _make_placeholder_tab(self, title, body):
        page = QTextBrowser()
        page.setHtml(f"""
        <div style="font-family:Microsoft YaHei, Segoe UI, sans-serif;background:#092B42;color:#F0F2F3;padding:28px;">
          <h2 style="color:#FDB338;">{title}</h2>
          <p>{body}</p>
        </div>
        """)
        return page

    def _replace_tab_widget(self, old_widget, new_widget, title):
        index = self.tabWidget.indexOf(old_widget)
        if index >= 0:
            self.tabWidget.removeTab(index)
            old_widget.deleteLater()
            self.tabWidget.insertTab(index, new_widget, title)
        else:
            self.tabWidget.addTab(new_widget, title)

    def _initialize_visual_tabs(self):
        self.web_view = self._make_placeholder_tab(
            "动态推演动画",
            "选择调度策略并点击“开始仿真”后，这里会加载车辆运行、任务状态和补能过程的动态推演。",
        )
        self.tabWidget.addTab(self.web_view, "▶ 动态推演动画")
        self.status_web_view = self._make_placeholder_tab(
            "路况与电价",
            "选择调度策略并点击“开始仿真”后，这里会加载道路拥堵、充电站负荷和分时电价状态面板。",
        )
        self.tabWidget.addTab(self.status_web_view, "▶ 路况与电价")

    def _make_run_token(self, strategy, scale):
        self.run_sequence += 1
        safe_strategy = "".join(ch.lower() if ch.isalnum() else "_" for ch in strategy)
        return f"{safe_strategy}_{scale}_{self.run_sequence}_{int(time.time() * 1000)}"

    def _ensure_dynamic_tab(self, recreate=False):
        if (
            QWebEngineView is not None
            and hasattr(self, "web_view")
            and isinstance(self.web_view, QWebEngineView)
        ):
            return
        if not self._webengine_runtime_available():
            self.log_msg("⚠️ 当前 Python 环境未检测到 QtWebEngineProcess.exe，动态推演将显示为说明页。")
            if not hasattr(self, "web_view"):
                self.web_view = self._make_placeholder_tab(
                    "动态推演动画",
                    "当前 Python 环境缺少 QtWebEngineProcess.exe，暂时无法嵌入动态网页。请确认使用项目 .venv 的 Python 并安装 PyQtWebEngine。",
                )
                self.tabWidget.addTab(self.web_view, "▶ 动态推演动画")
            return
        web_view = QWebEngineView()
        self._configure_web_view(web_view)
        if hasattr(self, "web_view"):
            self._replace_tab_widget(self.web_view, web_view, "▶ 动态推演动画")
        else:
            self.tabWidget.addTab(web_view, "▶ 动态推演动画")
        self.web_view = web_view

    def _ensure_status_tab(self, recreate=False):
        if (
            QWebEngineView is not None
            and hasattr(self, "status_web_view")
            and isinstance(self.status_web_view, QWebEngineView)
        ):
            return
        if not self._webengine_runtime_available():
            self.log_msg("⚠️ 当前 Python 环境未检测到 QtWebEngineProcess.exe，路况与电价页将显示为说明页。")
            if not hasattr(self, "status_web_view"):
                self.status_web_view = self._make_placeholder_tab(
                    "路况与电价",
                    "当前 Python 环境缺少 QtWebEngineProcess.exe，暂时无法嵌入状态网页。请确认使用项目 .venv 的 Python 并安装 PyQtWebEngine。",
                )
                self.tabWidget.addTab(self.status_web_view, "▶ 路况与电价")
            return
        status_web_view = QWebEngineView()
        self._configure_web_view(status_web_view)
        if hasattr(self, "status_web_view"):
            self._replace_tab_widget(self.status_web_view, status_web_view, "▶ 路况与电价")
        else:
            self.tabWidget.addTab(status_web_view, "▶ 路况与电价")
        self.status_web_view = status_web_view

    def _load_local_page(self, widget, html_path, title):
        if hasattr(widget, "load"):
            widget.load(QUrl("about:blank"))
            QApplication.processEvents()
            widget.load(QUrl.fromLocalFile(html_path))
            if hasattr(widget, "loadFinished"):
                widget.loadFinished.connect(
                    lambda ok, page_title=title, page_path=html_path: self.log_msg(
                        f"{'✅' if ok else '⚠️'} {page_title}页面加载{'成功' if ok else '失败'}: {page_path}"
                    )
            )
            return
        page_url = QUrl.fromLocalFile(html_path)
        QDesktopServices.openUrl(page_url)
        widget.setHtml(f"""
        <div style="font-family:Microsoft YaHei, Segoe UI, sans-serif;background:#092B42;color:#F0F2F3;padding:28px;">
          <h2 style="color:#FDB338;">{title}</h2>
          <p>页面文件已生成。当前项目路径包含中文，QtWebEngine 内嵌浏览器在本机加载 Chromium 资源时会崩溃，因此程序已改用系统浏览器打开该动画页，避免 UI 闪退。</p>
          <p>生成路径：{html_path}</p>
          <p><a style="color:#FDB338;" href="{page_url.toString()}">在浏览器中打开 {title}</a></p>
        </div>
        """)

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
                    f"充电速率 {detail.get('charging_rate', 0):.2f} kWh/min</li>"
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

        self.log_msg(
            f"▶ 策略: {strategy} | 规模: {scale} | 车辆数: {custom_vehicles} | "
            f"电量上限: {custom_battery} | 载重上限: {custom_weight}"
        )

        # 2. 运行底层仿真算法
        try:
            if strategy == "GUROBI":
                self.log_msg("📦 正在读取 Gurobi 静态求解结果...")
                scenario_path, scenario_payload = self._prepare_selected_scenario(
                    scale, custom_vehicles, custom_battery, custom_weight
                )
                result_path = (
                    resolve_gurobi_scenario_result_path(scenario_payload.get("scenario_id"))
                    if scenario_payload
                    else resolve_result_path("GUROBI", scale)
                )
                if not os.path.exists(result_path):
                    if scenario_payload:
                        self.log_msg("⚠️ 当前 scenario 尚无 Gurobi 结果文件。")
                        self.log_msg(f"   期望文件: {result_path}")
                        return
                    self.log_msg("🧠 未检测到 Gurobi 结果，正在尝试导出...")
                    try:
                        run_gurobi(scale)
                    except RuntimeError as gurobi_error:
                        self.log_msg(f"⚠️ Gurobi 当前不可用: {gurobi_error}")
                        self.log_msg("ℹ️ 当前 rl_lab 环境缺少 gurobipy，所以 Gurobi 页暂时无法生成。")
                        self.log_msg("ℹ️ 这不会影响其他动态策略的地图、指标和动画演示。")
                        return

                result_payload = self._load_json(result_path)
                if result_payload.get("animation_path"):
                    animation_path = resolve_runtime_path(result_payload.get("animation_path"))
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
                self._render_analysis_dashboard(
                    result_payload,
                    baseline_results=[],
                    score_title="策略评分分析 - Gurobi"
                )

                self._ensure_gurobi_tab()
                self.gurobi_result_view.setHtml(self._build_gurobi_result_page(result_payload, scale))
                status_html_path = get_resource_path(os.path.join("output", f"gurobi_status_panel_{scale}.html"), __file__)
                os.makedirs(os.path.dirname(status_html_path), exist_ok=True)
                DynamicCityVisualizer.render_status_panel_from_result(
                    result_payload=result_payload,
                    map_data=map_data,
                    save_path=status_html_path,
                    strategy_name=strategy,
                )
                self._ensure_status_tab()
                self._load_local_page(self.status_web_view, status_html_path, "路况与电价")
                self.tabWidget.setCurrentWidget(self.gurobi_result_view)
                self.log_msg(f"🏁 Gurobi 结果页已更新！目标值: {result_payload.get('objective_value', 0):.2f}")
                return

            import config
            scale_config = config.SCALES.get(scale, config.SCALES['medium'])

            if strategy == "RL_Agent":
                if False and self._selected_scenario_suite():
                    self.log_msg("⚠️ RL_Agent 当前读取预导出的 MARL 结果，暂未接入 scenario 对比模式。")
                    self.log_msg("   请切回普通随机仿真，或先让 RL/MARL 同学导出同 scenario_id 的结果。")
                    return
                scenario_path, scenario_payload = self._prepare_selected_scenario(
                    scale, custom_vehicles, custom_battery, custom_weight
                )
                self.log_msg("🧠 RL_Agent 已接入与其他策略相同的动态动画链路。")
                self.log_msg("ℹ️ 说明：RL_Agent/MARL 更建议按 small / medium / large 三种规模默认参数运行。")
                recommended = self.rl_recommended_params.get(scale, self.rl_recommended_params["medium"])
                self.log_msg(
                    f"ℹ️ 来自大作业物流车队的推荐参数：车辆数 {recommended['num_vehicles']} | "
                    f"电量上限 {recommended['battery']} | 载重上限 {recommended['weight']}"
                )
                if scenario_payload:
                    result_path = resolve_dynamic_scenario_result_path("MARL-PPO", scenario_payload.get("scenario_id"))
                    animation_path = None
                else:
                    result_path = resolve_result_path("MARL-PPO", scale)
                    animation_path = resolve_animation_path("MARL-PPO", scale)
                if not os.path.exists(result_path) or (animation_path and not os.path.exists(animation_path)):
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
                gurobi_baseline = self._load_gurobi_baseline(
                    scale,
                    custom_vehicles,
                    custom_battery,
                    custom_weight,
                    scenario_payload=scenario_payload,
                )
                self._render_analysis_dashboard(
                    result_payload,
                    baseline_results=gurobi_baseline,
                    comparison_title="策略对比分析 - RL_Agent vs Gurobi",
                    score_title="策略评分分析 - RL_Agent"
                )

                self._ensure_dynamic_tab()
                self.log_msg("🎞️ 正在按统一风格重建 RL_Agent 动态推演动画...")
                run_token = self._make_run_token(strategy, scale)
                unified_animation_path = get_resource_path(os.path.join("output", f"rl_agent_dynamic_{run_token}.html"), __file__)
                os.makedirs(os.path.dirname(unified_animation_path), exist_ok=True)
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
                status_html_path = get_resource_path(os.path.join("output", f"rl_agent_status_panel_{run_token}.html"), __file__)
                os.makedirs(os.path.dirname(status_html_path), exist_ok=True)
                DynamicCityVisualizer.render_status_panel_from_result(
                    result_payload=result_payload,
                    map_data=map_data,
                    save_path=status_html_path,
                    strategy_name=strategy,
                )
                self._ensure_status_tab()
                self._load_local_page(self.web_view, animation_to_load, "动态推演动画")
                self._load_local_page(self.status_web_view, status_html_path, "路况与电价")
                self.tabWidget.setCurrentWidget(self.web_view)
                self.log_msg(f"🏆 RL_Agent 演示已装载完成！当前读取固定规模结果: {scale}")
                return

            scenario_path, scenario_payload = self._prepare_selected_scenario(
                scale, custom_vehicles, custom_battery, custom_weight
            )

            engine = SimulationEngine(
                num_vehicles=custom_vehicles,  # <--- 使用你输入的真实车辆数！
                num_stations=scale_config['num_stations'],
                duration=scale_config['duration'],
                random_seed=config.RANDOM_SEED,
                map_path=resolve_fixed_map_path(scale),
                max_battery=custom_battery,
                max_capacity=custom_weight,
                scenario_path=scenario_path
            )
            results = engine.run(strategy=strategy, verbose=False)
            if scenario_payload:
                scenario_result_path = resolve_dynamic_scenario_result_path(
                    strategy, scenario_payload.get("scenario_id")
                )
                os.makedirs(os.path.dirname(scenario_result_path), exist_ok=True)
                with open(scenario_result_path, "w", encoding="utf-8") as f:
                    json.dump(results, f, ensure_ascii=False, indent=2)
                self.log_msg(f"📄 当前策略 scenario 结果已保存: {scenario_result_path}")

            # 3. 渲染深蓝工业风轨迹图 (带贴图版)，并嵌进坑位
            fig_map, ax_map = self.plotter.plot_industrial_routes(
                engine=engine,
                results=results,
                title=f"全域轨迹拓扑图 - {strategy}",
                icons=self.my_icons  # <--- 必须加上这一行，把你的贴图字典传进去！
            )
            self.embed_figure(fig_map, self.canvas_map)

            # 4. 雷达图固定使用同规模 Gurobi 静态最优作为基准线。
            self.log_msg("正在读取同规模 Gurobi 静态基准，用于雷达矩阵对比...")
            baseline_results = self._load_gurobi_baseline(
                scale,
                custom_vehicles,
                custom_battery,
                custom_weight,
                scenario_payload=scenario_payload,
            )

            # 5. 渲染 1x2 双联数据中台大屏，并嵌进 canvas_radar 坑位
            results['strategy'] = strategy
            self.log_msg(
                "📌 当前策略指标: "
                f"总成本={results.get('total_cost', 0):.2f}, "
                f"距离={results.get('distance_cost', 0):.2f}, "
                f"补能={results.get('charging_cost', 0):.2f}, "
                f"延误={results.get('delay_penalty', 0):.2f}, "
                f"未完成/死单={results.get('failure_penalty', 0):.2f}, "
                f"完成={results.get('completed_tasks', 0)}, "
                f"失败={results.get('failed_tasks', 0)}, "
                f"未完成={results.get('pending_tasks', 0)}"
            )
            fig_dashboard, axes_dashboard = self._render_analysis_dashboard(
                results,
                baseline_results=baseline_results,
                comparison_title="策略对比分析 - 动态策略 vs Gurobi",
                score_title="策略评分分析"
            )



            # --- 【第1步新增代码：生成动态HTML并嵌入】 ---
            self.log_msg("🎞️ 正在生成动态推演动画...")
            viz = DynamicCityVisualizer(engine, results)
            run_token = self._make_run_token(strategy, scale)
            html_path = get_resource_path(os.path.join("output", f"dynamic_dashboard_{run_token}.html"), __file__)
            os.makedirs(os.path.dirname(html_path), exist_ok=True)
            viz.render_dynamic_report(html_path)
            status_html_path = get_resource_path(os.path.join("output", f"dynamic_status_panel_{run_token}.html"), __file__)
            os.makedirs(os.path.dirname(status_html_path), exist_ok=True)
            viz.render_status_panel(status_html_path)

            # 动态创建一个内置浏览器窗口并加载网页
            self._ensure_dynamic_tab()
            self._ensure_status_tab()

                # 让内置浏览器加载刚刚生成的 HTML 文件
            self._load_local_page(self.web_view, html_path, "动态推演动画")
            self._load_local_page(self.status_web_view, status_html_path, "路况与电价")
            self.tabWidget.setCurrentWidget(self.web_view)
            self.log_msg(f"📄 动态推演动画文件: {html_path}")
            self.log_msg(f"📄 路况与电价页面文件: {status_html_path}")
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
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_ShareOpenGLContexts)
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_UseSoftwareOpenGL)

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

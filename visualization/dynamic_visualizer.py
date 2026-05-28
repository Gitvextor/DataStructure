"""
visualization/dynamic_visualizer.py - 极致视觉拖尾动态感知系统 (物理蛛网点亮全城版)
"""
import os
import base64
import math
from types import SimpleNamespace
import networkx as nx
from pyecharts import options as opts
from pyecharts.charts import Grid, Graph, Line, Scatter, Timeline
from pyecharts.globals import ThemeType
from pyecharts.commons.utils import JsCode
import config
from visualization.display_coords import DisplayCoordinateProjector

class DynamicCityVisualizer:
    def __init__(self, engine, results):
        self.engine = engine
        self.results = results
        self.history = results['history']

        self.pos = engine.graph.node_positions
        self.display_projector = DisplayCoordinateProjector(
            self.pos,
            DisplayCoordinateProjector.graph_edge_pairs(engine.graph),
        )
        all_x = [coord[0] for coord in self.pos.values()]
        all_y = [coord[1] for coord in self.pos.values()]
        self.min_x, self.max_x = min(all_x) - 5, max(all_x) + 5
        self.min_y, self.max_y = min(all_y) - 5, max(all_y) + 5

        self.C01_BG = "#092B42"
        self.C02_GRID = "#105186"
        self.C03_TEXT = "#F0F2F3"
        self.C04_HILITE = "#FFE600"

        self.colors = [
            '#FF3366', '#00E676', '#00D2FF', '#FFD700', '#B388FF', '#FF6D00',
            '#18FFFF', '#69F0AE', '#FF5252', '#E040FB', '#40C4FF', '#EEFF41',
            '#FFAB40', '#FF4081', '#7C4DFF', '#536DFE', '#64FFDA', '#B2FF59',
            '#FFFF00', '#FF6E40', '#F50057', '#00B0FF', '#1DE9B6', '#C6FF00'
        ]

        self.icon_van = self._get_base64_icon("visualization/van.png")
        self.icon_depot = self._get_base64_icon("visualization/warehouse.png")
        self.icon_station = self._get_base64_icon("visualization/charging.png")

        self.status_map = {
            "IDLE": "空闲待命", "EN_ROUTE_TO_TASK": "前往揽收货件",
            "EN_ROUTE_TO_STATION": "前往补能点", "CHARGING": "排队/补能中",
            "DELIVERING": "配送履约中", "RETURNING": "空车返仓补货"
        }

        # 预先生成路网白线数据
        self.nodes_data, self.links_data = self._generate_graph_data()

    def _generate_graph_data(self):
        """兼容各种图结构的高可用白线提取器"""
        nodes_data = []
        links_data = []
        try:
            G = None
            if hasattr(self.engine.graph, 'edges'): G = self.engine.graph
            elif hasattr(self.engine.graph, 'graph') and hasattr(self.engine.graph.graph, 'edges'): G = self.engine.graph.graph
            elif hasattr(self.engine.graph, 'G') and hasattr(self.engine.graph.G, 'edges'): G = self.engine.graph.G

            if G is not None:
                for n in G.nodes():
                    if n in self.pos:
                        # 必须给节点大小为1，否则ECharts可能会吞掉连线
                        nodes_data.append({"name": str(n), "value": [self.pos[n][0], self.pos[n][1]], "symbolSize": 1})
                seen_edges = set()
                for u, v in G.edges():
                    edge_key = tuple(sorted((u, v)))
                    if edge_key not in seen_edges:
                        if u in self.pos and v in self.pos:
                            seen_edges.add(edge_key)
                            links_data.append({"source": str(u), "target": str(v)})
        except Exception as e:
            print(f"[UI] 底层蛛网数据解析失败: {e}")

        return nodes_data, links_data

    def _get_base64_icon(self, filepath):
        abs_path = os.path.abspath(filepath)
        if not os.path.exists(abs_path): return "circle"
        with open(abs_path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode('utf-8')
            return f"image://data:image/png;base64,{encoded}"

    @staticmethod
    def _minute_to_hour(minute_value):
        return (float(minute_value) / 60.0) % 24.0

    @classmethod
    def _is_peak_hour(cls, minute_value):
        hour = cls._minute_to_hour(minute_value)
        for start, end in [(7, 9), (16, 18)]:
            if start <= hour < end:
                return True
        return False

    @classmethod
    def _price_multiplier(cls, minute_value):
        hour = cls._minute_to_hour(minute_value)
        if 10 <= hour < 12 or 14 <= hour < 19:
            return 1.70
        if 8 <= hour < 10 or 12 <= hour < 14 or 19 <= hour < 24:
            return 1.00
        return 0.38

    @staticmethod
    def _station_base_price(station_detail):
        if not station_detail:
            return float(getattr(config, "CHARGING_COST_PER_KWH", 1.5))
        if station_detail.get("type") == "RS":
            return float(
                station_detail.get(
                    "base_cost",
                    getattr(config, "CHARGING_COST_PER_KWH", 1.5),
                )
            )
        return float(getattr(config, "CHARGING_COST_PER_KWH", 1.5))

    @classmethod
    def _station_current_price(cls, station_detail, minute_value):
        if not station_detail:
            return float(getattr(config, "CHARGING_COST_PER_KWH", 1.5))
        if station_detail.get("type") == "BSS":
            return float(station_detail.get("swap_cost", getattr(config, "SWAP_COST_FIXED", 50.0)))
        return cls._station_base_price(station_detail) * cls._price_multiplier(minute_value)

    @staticmethod
    def _build_map_payload_from_engine(engine):
        graph_wrapper = engine.graph
        graph_obj = getattr(graph_wrapper, "graph", graph_wrapper)
        station_details = {}
        for node_id, station in engine.stations.items():
            if getattr(station, "type", None) and getattr(station.type, "name", "") == "BSS":
                station_details[str(node_id)] = {
                    "type": "BSS",
                    "swap_time": float(getattr(config, "SWAP_TIME_FIXED", 10.0)),
                    "swap_cost": float(getattr(config, "SWAP_COST_FIXED", 50.0)),
                }
            else:
                station_details[str(node_id)] = {
                    "type": "RS",
                    "num_slots": int(getattr(station, "num_slots", getattr(config, "DEFAULT_NUM_SLOTS", 2))),
                    "charging_rate": float(getattr(station, "charging_rate", getattr(config, "DEFAULT_CHARGING_RATE", 1.0))),
                    "base_cost": float(getattr(config, "CHARGING_COST_PER_KWH", 1.5)),
                    "service_fee": float(getattr(config, "CHARGING_TIPS", 1.2)) if hasattr(config, "CHARGING_TIPS") else 0.0,
                }

        edge_rows = []
        for u, v, attrs in graph_obj.edges(data=True):
            edge_rows.append(
                {
                    "u": int(u),
                    "v": int(v),
                    "distance": float(attrs.get("distance", 0.0)),
                    "base_travel_time": float(attrs.get("base_travel_time", attrs.get("travel_time", 0.0))),
                    "travel_time": float(attrs.get("travel_time", 0.0)),
                    "road_level": attrs.get("road_level", "normal"),
                    "normal_congestion_coefficient": float(attrs.get("normal_congestion_coefficient", 1.0)),
                }
            )

        node_rows = {
            str(node_id): {"node_type": graph_obj.nodes[node_id].get("node_type", "road")}
            for node_id in graph_obj.nodes()
        }
        return {
            "city_size": float(getattr(graph_wrapper, "city_size", 50.0)),
            "depot_id": int(getattr(graph_wrapper, "depot_id", 0)),
            "station_ids": [int(node_id) for node_id in getattr(graph_wrapper, "station_ids", [])],
            "station_details": station_details,
            "one_way_edges": [list(edge) for edge in getattr(graph_wrapper, "one_way_edges", [])],
            "node_positions": {
                str(node_id): [float(pos[0]), float(pos[1])]
                for node_id, pos in getattr(graph_wrapper, "node_positions", {}).items()
            },
            "nodes": node_rows,
            "edges": edge_rows,
        }

    @classmethod
    def _build_times_for_payload(cls, result_payload):
        history = result_payload.get("history") if isinstance(result_payload, dict) else None
        if isinstance(history, dict) and history.get("time"):
            return list(history["time"])
        scale = result_payload.get("scale", "medium") if isinstance(result_payload, dict) else "medium"
        duration_map = {"small": 240, "medium": 480, "large": 1440}
        duration = duration_map.get(scale, 480)
        step = max(20, duration // 8)
        return list(range(0, duration + step, step))

    @classmethod
    def _build_price_series(cls, times, station_details):
        rs_prices = []
        rs_nodes = [
            detail for detail in station_details.values()
            if detail.get("type") == "RS"
        ]
        default_base = float(getattr(config, "CHARGING_COST_PER_KWH", 1.5))
        for minute_value in times:
            if rs_nodes:
                value = sum(cls._station_current_price(detail, minute_value) for detail in rs_nodes) / len(rs_nodes)
            else:
                value = default_base * cls._price_multiplier(minute_value)
            rs_prices.append(round(float(value), 3))
        return rs_prices

    @classmethod
    def _build_price_chart(cls, times, current_index, station_details):
        labels = [f"T+{int(round(t))}" for t in times]
        prices = cls._build_price_series(times, station_details)
        current_prices = [None] * len(prices)
        if 0 <= current_index < len(prices):
            current_prices[current_index] = prices[current_index]

        line = Line()
        line.add_xaxis(labels)
        line.add_yaxis(
            "电价波动",
            prices,
            is_smooth=True,
            symbol="none",
            linestyle_opts=opts.LineStyleOpts(color="#00D2FF", width=3),
            label_opts=opts.LabelOpts(is_show=False),
            areastyle_opts=opts.AreaStyleOpts(opacity=0.12, color="#00D2FF"),
        )
        line.add_yaxis(
            "当前时刻",
            current_prices,
            symbol="circle",
            symbol_size=10,
            linestyle_opts=opts.LineStyleOpts(opacity=0),
            itemstyle_opts=opts.ItemStyleOpts(color="#FDB338"),
            label_opts=opts.LabelOpts(is_show=False),
        )
        line.set_global_opts(
            title_opts=opts.TitleOpts(
                title="实时电价波动窗",
                pos_left="4%",
                pos_top="0%",
                title_textstyle_opts=opts.TextStyleOpts(color="#F0F2F3", font_size=18),
            ),
            legend_opts=opts.LegendOpts(pos_right="4%", pos_top="0%", textstyle_opts=opts.TextStyleOpts(color="#F0F2F3")),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(color="#8FB7D4", font_size=10, interval="auto"),
                axisline_opts=opts.AxisLineOpts(linestyle_opts=opts.LineStyleOpts(color="#105186")),
                axistick_opts=opts.AxisTickOpts(is_show=False),
            ),
            yaxis_opts=opts.AxisOpts(
                name="元 / kWh",
                name_textstyle_opts=opts.TextStyleOpts(color="#8FB7D4"),
                splitline_opts=opts.SplitLineOpts(is_show=True, linestyle_opts=opts.LineStyleOpts(color="#105186", opacity=0.28)),
                axislabel_opts=opts.LabelOpts(color="#8FB7D4"),
            ),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
        )
        return line

    @classmethod
    def _build_traffic_nodes(cls, map_data, current_snap, minute_value):
        node_positions = {
            int(node_id): tuple(coords)
            for node_id, coords in map_data.get("node_positions", {}).items()
        }
        display_projector = DisplayCoordinateProjector.from_map_data(map_data)
        station_details = map_data.get("station_details", {})
        station_nodes = {int(node_id) for node_id in map_data.get("station_ids", [])}
        depot_id = int(map_data.get("depot_id", 0))
        nodes = []

        for node_id, coords in node_positions.items():
            x, y = float(coords[0]), float(coords[1])
            if node_id == depot_id:
                nodes.append(
                    {
                        "name": f"仓库 {node_id}",
                        "value": [x, y],
                        "symbolSize": 18,
                        "itemStyle": {"color": "#00D2FF"},
                        "tooltip_text": f"中央仓库 {node_id}",
                    }
                )
            elif node_id in station_nodes:
                detail = station_details.get(str(node_id), {})
                active_count = 0
                for v_info in current_snap.values():
                    if abs(float(v_info.get("x", -999)) - x) < 0.15 and abs(float(v_info.get("y", -999)) - y) < 0.15:
                        active_count += 1
                current_price = cls._station_current_price(detail, minute_value)
                station_type = detail.get("type", "RS")
                station_text = (
                    f"充电站 {node_id}<br/>类型: {station_type}"
                    f"<br/>当前补能价格: {current_price:.2f}"
                    f"<br/>站内车辆: {active_count}"
                )
                nodes.append(
                    {
                        "name": f"站点 {node_id}",
                        "value": [x, y],
                        "symbolSize": 12 if station_type == "RS" else 14,
                        "itemStyle": {"color": "#69F0AE" if station_type == "RS" else "#B388FF"},
                        "tooltip_text": station_text,
                    }
                )
            else:
                nodes.append(
                    {
                        "name": str(node_id),
                        "value": [x, y],
                        "symbolSize": 4,
                        "itemStyle": {"color": "rgba(255,255,255,0.20)"},
                        "tooltip_text": f"路网节点 {node_id}",
                    }
                )

        for vehicle_id, v_info in current_snap.items():
            display_x, display_y = display_projector.project_vehicle(
                float(v_info.get("x", 0.0)),
                float(v_info.get("y", 0.0)),
            )
            nodes.append(
                {
                    "name": f"V-{vehicle_id}",
                    "value": [display_x, display_y],
                    "symbolSize": 9,
                    "itemStyle": {"color": "#FFD700"},
                    "tooltip_text": (
                        f"车辆 {vehicle_id}<br/>状态: {v_info.get('status', 'IDLE')}"
                        f"<br/>电量: {float(v_info.get('battery', 0.0)):.1f}%"
                        f"<br/>载重: {float(v_info.get('load', 0.0)):.1f} kg"
                    ),
                }
            )
        return nodes

    @classmethod
    def _build_traffic_links(cls, map_data, current_snap, minute_value, pending_value=0):
        edges = map_data.get("edges", [])
        one_way_edges = {
            (int(item[0]), int(item[1]))
            for item in map_data.get("one_way_edges", [])
        }
        seen = set()
        links = []
        vehicle_states = list(current_snap.values())
        active_vehicle_ratio = 0.0
        if vehicle_states:
            active_count = sum(1 for item in vehicle_states if item.get("status") not in ("IDLE", "RETURNING"))
            active_vehicle_ratio = active_count / max(len(vehicle_states), 1)
        pending_ratio = min(float(pending_value) / 20.0, 1.0)
        peak_boost = 0.18 if cls._is_peak_hour(minute_value) else 0.0

        for edge in edges:
            u = int(edge.get("u"))
            v = int(edge.get("v"))
            is_one_way = (u, v) in one_way_edges
            key = ("oneway", u, v) if is_one_way else tuple(sorted((u, v)))
            if key in seen:
                continue
            seen.add(key)

            road_level = edge.get("road_level", "normal")
            base_index = {"busy": 0.72, "normal": 0.42, "smooth": 0.22}.get(road_level, 0.42)
            traffic_index = min(1.0, base_index + peak_boost + active_vehicle_ratio * 0.12 + pending_ratio * 0.10)

            if is_one_way:
                color = "#FFD54F"
                width = 3.2
            elif traffic_index >= 0.82:
                color = "#FF5252"
                width = 3.0
            elif traffic_index >= 0.58:
                color = "#FF9800"
                width = 2.5
            elif traffic_index <= 0.30:
                color = "#26C6DA"
                width = 1.6
            else:
                color = "#90A4AE"
                width = 1.9

            links.append(
                {
                    "source": str(u),
                    "target": str(v),
                    "one_way": is_one_way,
                    "road_level": road_level,
                    "traffic_index": float(round(traffic_index, 3)),
                    "lineStyle": {"color": color, "width": width, "opacity": 0.95 if is_one_way else 0.82},
                }
            )
        return links

    @classmethod
    def _build_traffic_map(cls, map_data, current_snap, minute_value, pending_value=0):
        nodes = cls._build_traffic_nodes(map_data, current_snap, minute_value)
        links = cls._build_traffic_links(map_data, current_snap, minute_value, pending_value)
        scatter = Scatter(init_opts=opts.InitOpts(bg_color="#092B42"))
        scatter.add_xaxis([""])

        depot_nodes = [node for node in nodes if node["name"].startswith("仓库")]
        station_nodes = [node for node in nodes if node["name"].startswith("站点")]
        vehicle_nodes = [node for node in nodes if node["name"].startswith("V-")]
        road_nodes = [
            node for node in nodes
            if not node["name"].startswith("仓库")
            and not node["name"].startswith("站点")
            and not node["name"].startswith("V-")
        ]

        def _ensure_placeholder(series_data):
            if series_data:
                return series_data
            return [{"name": "placeholder", "value": [-999, -999], "symbolSize": 0, "tooltip_text": ""}]

        scatter.add_yaxis(
            "路网节点",
            _ensure_placeholder(road_nodes),
            symbol="circle",
            symbol_size=6,
            label_opts=opts.LabelOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(
                formatter=JsCode(
                    "function(params){var d=params.data||{}; return d.tooltip_text || params.name || '';}"
                )
            ),
        )
        scatter.add_yaxis(
            "仓库",
            _ensure_placeholder(depot_nodes),
            symbol="rect",
            symbol_size=16,
            label_opts=opts.LabelOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(
                formatter=JsCode(
                    "function(params){var d=params.data||{}; return d.tooltip_text || params.name || '';}"
                )
            ),
        )
        scatter.add_yaxis(
            "站点",
            _ensure_placeholder(station_nodes),
            symbol="diamond",
            symbol_size=14,
            label_opts=opts.LabelOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(
                formatter=JsCode(
                    "function(params){var d=params.data||{}; return d.tooltip_text || params.name || '';}"
                )
            ),
        )
        scatter.add_yaxis(
            "车辆",
            _ensure_placeholder(vehicle_nodes),
            symbol="pin",
            symbol_size=18,
            label_opts=opts.LabelOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(
                formatter=JsCode(
                    "function(params){var d=params.data||{}; return d.tooltip_text || params.name || '';}"
                )
            ),
        )

        road_graph = Graph()
        road_graph.add(
            "拥堵路段动态小地图",
            nodes=nodes,
            links=links,
            coordinate_system="cartesian2d",
            layout="none",
            is_layout_animation=False,
            label_opts=opts.LabelOpts(is_show=False),
            edge_symbol=["none", "none"],
            itemstyle_opts=opts.ItemStyleOpts(color="rgba(255,255,255,0)"),
            tooltip_opts=opts.TooltipOpts(
                formatter=JsCode(
                    """
                    function(params) {
                        if (params.dataType === 'edge') {
                            var data = params.data || {};
                            var source = data.source || '';
                            var target = data.target || '';
                            var tip = '路段 ' + source + ' → ' + target;
                            tip += '<br/>道路等级: ' + (data.road_level || 'normal');
                            tip += '<br/>当前拥堵指数: ' + Number(data.traffic_index || 0).toFixed(2);
                            if (data.one_way) {
                                tip += '<br/><span style="color:#FFD54F">单行线</span>';
                            }
                            return tip;
                        }
                        var node = params.data || {};
                        return node.tooltip_text || params.name || '';
                    }
                    """
                )
            ),
        )
        scatter.overlap(road_graph)
        scatter.set_global_opts(
            title_opts=opts.TitleOpts(
                title="拥堵路段动态小地图",
                subtitle="黄色 = 单行线 | 红橙 = 拥堵路段",
                pos_left="4%",
                pos_top="36%",
                title_textstyle_opts=opts.TextStyleOpts(color="#F0F2F3", font_size=18),
                subtitle_textstyle_opts=opts.TextStyleOpts(color="#FFD54F", font_size=11),
            ),
            xaxis_opts=opts.AxisOpts(
                type_="value",
                min_=-2,
                max_=float(map_data.get("city_size", 50.0)) + 2,
                axislabel_opts=opts.LabelOpts(is_show=False),
                axisline_opts=opts.AxisLineOpts(is_show=False),
                axistick_opts=opts.AxisTickOpts(is_show=False),
                splitline_opts=opts.SplitLineOpts(is_show=True, linestyle_opts=opts.LineStyleOpts(color="#105186", opacity=0.20)),
            ),
            yaxis_opts=opts.AxisOpts(
                type_="value",
                min_=-2,
                max_=float(map_data.get("city_size", 50.0)) + 2,
                axislabel_opts=opts.LabelOpts(is_show=False),
                axisline_opts=opts.AxisLineOpts(is_show=False),
                axistick_opts=opts.AxisTickOpts(is_show=False),
                splitline_opts=opts.SplitLineOpts(is_show=True, linestyle_opts=opts.LineStyleOpts(color="#105186", opacity=0.20)),
            ),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger="item"),
        )
        return scatter

    @classmethod
    def render_status_panel_from_result(cls, result_payload, map_data, save_path, strategy_name=""):
        history = result_payload.get("history", {}) if isinstance(result_payload, dict) else {}
        times = cls._build_times_for_payload(result_payload)
        snapshots = history.get("vehicles_snapshot", []) if isinstance(history, dict) else []
        pending_series = history.get("pending_tasks", []) if isinstance(history, dict) else []

        timeline = Timeline(
            init_opts=opts.InitOpts(theme=ThemeType.DARK, width="100%", height="96vh", bg_color="#092B42")
        )

        for idx, minute_value in enumerate(times):
            current_snap = snapshots[idx] if idx < len(snapshots) and isinstance(snapshots[idx], dict) else {}
            pending_value = pending_series[idx] if idx < len(pending_series) else 0
            price_chart = cls._build_price_chart(times, idx, map_data.get("station_details", {}))
            traffic_map = cls._build_traffic_map(map_data, current_snap, minute_value, pending_value)

            grid = Grid(init_opts=opts.InitOpts(bg_color="#092B42"))
            grid.add(price_chart, grid_opts=opts.GridOpts(pos_left="5%", pos_right="5%", pos_top="8%", height="24%"))
            grid.add(traffic_map, grid_opts=opts.GridOpts(pos_left="5%", pos_right="5%", pos_top="38%", height="52%"))
            timeline.add(grid, f"{int(round(minute_value))}min")

        timeline.add_schema(
            is_auto_play=True,
            play_interval=250,
            is_loop_play=True,
            control_position="left",
            pos_bottom="12px",
            width="94%",
            pos_left="center",
            label_opts=opts.LabelOpts(color="#F0F2F3"),
            itemstyle_opts=opts.ItemStyleOpts(color="#105186"),
        )
        timeline.render(save_path)

    def render_status_panel(self, save_path="output/dynamic_status_panel.html"):
        map_data = self._build_map_payload_from_engine(self.engine)
        payload = {
            "history": self.history,
            "scale": self.results.get("scale", "medium"),
            "method": self.results.get("method", self.results.get("strategy", "")),
        }
        self.render_status_panel_from_result(payload, map_data, save_path, payload.get("method", ""))

    @classmethod
    def _build_engine_proxy_from_result(cls, result_payload, map_data):
        node_positions = {
            int(node_id): tuple(coords)
            for node_id, coords in map_data.get("node_positions", {}).items()
        }
        graph_obj = nx.Graph()
        for node_id in node_positions:
            node_meta = map_data.get("nodes", {}).get(str(node_id), {})
            graph_obj.add_node(node_id, **node_meta)

        seen_edges = set()
        for edge in map_data.get("edges", []):
            u = int(edge.get("u"))
            v = int(edge.get("v"))
            edge_key = tuple(sorted((u, v)))
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)
            graph_obj.add_edge(u, v, **edge)

        existing_nodes = list(node_positions.keys())
        task_rows = sorted(
            result_payload.get("task_results", []),
            key=lambda item: (float(item.get("generation_time", 0.0)), int(item.get("location_node", 0))),
        )
        for task_row in task_rows:
            location_node = int(task_row.get("location_node", 0))
            location_coords = task_row.get("location_coords")
            if not location_coords or len(location_coords) < 2 or location_node in node_positions:
                continue

            x, y = float(location_coords[0]), float(location_coords[1])
            node_positions[location_node] = (x, y)
            graph_obj.add_node(
                location_node,
                node_type="task",
                created_at=float(task_row.get("generation_time", 0.0)),
            )

            nearest = []
            for node_id in existing_nodes:
                nx_pos, ny_pos = node_positions[node_id]
                nearest.append((math.hypot(x - nx_pos, y - ny_pos), node_id))
            nearest.sort(key=lambda item: item[0])

            for distance, node_id in nearest[:3]:
                if distance <= 1e-9:
                    continue
                travel_time = distance / max(float(getattr(config, "DEFAULT_SPEED", 40.0)), 1e-6) * 60.0
                graph_obj.add_edge(
                    location_node,
                    node_id,
                    distance=distance,
                    base_travel_time=travel_time,
                    travel_time=travel_time,
                    road_level="task_access",
                )
            existing_nodes.append(location_node)

        graph_proxy = SimpleNamespace(
            node_positions=node_positions,
            station_ids=[int(node_id) for node_id in map_data.get("station_ids", [])],
            depot_id=int(map_data.get("depot_id", 0)),
            graph=graph_obj,
        )

        stations = {}
        for node_id, detail in map_data.get("station_details", {}).items():
            station_type = detail.get("type", "RS")
            stations[int(node_id)] = SimpleNamespace(
                num_slots=int(detail.get("num_slots", 0 if station_type == "BSS" else 2)),
                type=SimpleNamespace(name=station_type),
            )

        tasks_by_id = {}
        failed_tasks = []
        for task_row in result_payload.get("task_results", []):
            location_node = int(task_row.get("location_node", 0))
            location_coords = task_row.get("location_coords")
            if not location_coords:
                # 兼容老结果：如果 JSON 里没写坐标，就尝试用固定地图反查。
                # 新版 MARL 结果会直接携带 location_coords，因为任务节点通常是运行时临时节点。
                location_coords = node_positions.get(location_node)

            if location_coords and len(location_coords) >= 2:
                location_coords = (float(location_coords[0]), float(location_coords[1]))
            else:
                print(
                    f"[Dynamic] skip task {task_row.get('task_id')} without coordinates "
                    f"(location_node={location_node})"
                )
                continue

            task_obj = SimpleNamespace(
                id=int(task_row.get("task_id", 0)),
                generation_time=float(task_row.get("generation_time", 0.0)),
                deadline=float(task_row.get("deadline", 0.0)),
                location_node=location_node,
                location_coords=location_coords,
                weight=float(task_row.get("weight", 0.0)),
            )
            tasks_by_id[task_obj.id] = task_obj
            status_value = str(task_row.get("status", "")).upper()
            if status_value in {"FAILED", "TIMEOUT", "TIMED_OUT", "DEAD"}:
                failed_tasks.append(task_obj)

        return SimpleNamespace(
            graph=graph_proxy,
            stations=stations,
            tasks_by_id=tasks_by_id,
            failed_tasks=failed_tasks,
        )

    @classmethod
    def render_dynamic_report_from_result(cls, result_payload, map_data, save_path, strategy_name=""):
        proxy_engine = cls._build_engine_proxy_from_result(result_payload, map_data)
        proxy_results = dict(result_payload)
        if strategy_name:
            proxy_results["method"] = strategy_name
            proxy_results["strategy"] = strategy_name
        visualizer = cls(proxy_engine, proxy_results)
        visualizer.render_dynamic_report(save_path)

    def render_dynamic_report(self, save_path="output/dynamic_dashboard.html"):
        tl = Timeline(init_opts=opts.InitOpts(theme=ThemeType.DARK, width="100%", height="96vh", bg_color=self.C01_BG))

        valid_frames = []
        snapshots = self.history.get('vehicles_snapshot', [])
        for i, t in enumerate(self.history['time']):
            current_snap = snapshots[i] if i < len(snapshots) else {}
            valid_frames.append((i, t, current_snap))

        TAIL_LENGTH = 6
        vehicle_tails = {}
        active_lists = self.history.get('active_tasks_list', [])

        for frame_idx, (orig_i, t, current_snap) in enumerate(valid_frames):
            scatter = Scatter(init_opts=opts.InitOpts(
                bg_color=self.C01_BG,
                animation_opts=opts.AnimationOpts(animation_duration_update=250, animation_easing_update="linear")
            ))
            scatter.add_xaxis([""])

            # 静态基建
            station_data = []
            for s_id, station_obj in self.engine.stations.items():
                coord = self.pos[s_id]
                charging_vs = [f"V-{v_id}" for v_id, v_info in current_snap.items()
                               if abs(v_info['x'] - coord[0]) < 0.1 and abs(v_info['y'] - coord[1]) < 0.1
                               and v_info.get('status') in ['CHARGING', 'EN_ROUTE_TO_STATION']]
                status_str = f"服务中: {', '.join(charging_vs)}" if charging_vs else "空闲中"
                station_data.append({"name": f"充电站 {s_id}", "value": [coord[0], coord[1], station_obj.num_slots, status_str]})
            if not station_data: station_data.append({"value": [self.min_x, self.min_y, 0, ""], "symbolSize": 0})

            depot_data = []
            if 0 in self.pos: depot_data.append({"value": [self.pos[0][0], self.pos[0][1], "调度中心枢纽"], "name": "中央仓库"})
            if not depot_data: depot_data.append({"value": [self.min_x, self.min_y, ""], "symbolSize": 0})

            # 全生命周期任务
            current_active = active_lists[orig_i] if orig_i < len(active_lists) else []
            # 小白说明：
            # JSON 回放时，任务 id 可能从 int 变成 str；如果这里直接用原值匹配，
            # RL_Agent/MARL 的任务生命周期就会对不上，网页里看起来像“没有任务点”。
            # 统一转成字符串后，实时仿真和结果回放两条链路都能稳定显示任务点。
            active_dict = {}
            for item in current_active:
                try:
                    t_id, status = item[0], item[1]
                except Exception:
                    continue
                active_dict[str(t_id)] = str(status).upper()

            task_normal_data, task_dying_data, task_assigned_data, task_dead_data = [], [], [], []

            for task_id, task_obj in self.engine.tasks_by_id.items():
                if t < task_obj.generation_time: continue
                # 回放结果优先使用导出的真实任务坐标；实时仿真则继续按任务节点坐标取值。
                coord = getattr(task_obj, "location_coords", None)
                if coord is None:
                    coord = self.pos.get(task_obj.location_node)
                if coord is None:
                    continue
                display_x, display_y = self.display_projector.snap_task_to_roadside(
                    coord[0],
                    coord[1],
                    task_id,
                )
                data_point = {"name": f"订单 {task_id}", "value": [display_x, display_y, task_obj.weight, task_obj.generation_time, task_id, task_obj.deadline]}
                task_key = str(task_id)

                if task_key in active_dict:
                    if active_dict[task_key] == "PENDING":
                        if task_obj.deadline - t <= 45: task_dying_data.append(data_point)
                        else: task_normal_data.append(data_point)
                    else:
                        task_assigned_data.append(data_point)
                elif task_obj in self.engine.failed_tasks and t >= task_obj.deadline:
                    task_dead_data.append(data_point)

            if not task_normal_data: task_normal_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})
            if not task_dying_data: task_dying_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})
            if not task_assigned_data: task_assigned_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})
            if not task_dead_data: task_dead_data.append({"value": [self.min_x, self.min_y, 0, 0, "", 0], "symbolSize": 0})

            # 车辆与流星拖尾
            v_data_list, tail_data_list = [], []

            for v_idx, (v_id, v_info) in enumerate(current_snap.items()):
                x, y = self.display_projector.project_vehicle(v_info['x'], v_info['y'])
                bat, load = v_info.get('battery', 0), v_info.get('load', 0)
                status_zh = self.status_map.get(v_info.get('status', 'IDLE'), v_info.get('status', 'IDLE'))
                task_str = f"前往单号 {v_info.get('task')}" if str(v_info.get('task', '无')) != "无" else "无任务"
                v_color = self.colors[v_idx % len(self.colors)]

                if v_id not in vehicle_tails: vehicle_tails[v_id] = []
                vehicle_tails[v_id].append((x, y))
                if len(vehicle_tails[v_id]) > TAIL_LENGTH: vehicle_tails[v_id].pop(0)

                history_points = vehicle_tails[v_id]
                if len(history_points) > 1:
                    dense_points = []
                    steps = 6
                    for age_idx in range(len(history_points) - 1):
                        x1, y1 = history_points[age_idx]
                        x2, y2 = history_points[age_idx + 1]
                        for step in range(steps):
                            dense_points.append((x1 + (x2 - x1) * (step / steps), y1 + (y2 - y1) * (step / steps)))
                    dense_points.append(history_points[-1])

                    total_dense = len(dense_points)
                    for idx, (tx, ty) in enumerate(dense_points[:-1]):
                        fade_factor = (idx + 1) / total_dense
                        tail_data_list.append({
                            "name": f"tail_{v_id}", "value": [tx, ty],
                            "symbolSize": 2 + fade_factor * 12,
                            "itemStyle": {"color": v_color, "opacity": 0.05 + fade_factor * 0.7}
                        })

                v_data_list.append({"name": f"Fleet V-{v_id}", "value": [x, y, bat, load, status_zh, task_str, v_color]})

            if not tail_data_list: tail_data_list.append({"value": [self.min_x, self.min_y], "symbolSize": 0, "itemStyle": {"opacity": 0}})
            if not v_data_list: v_data_list.append({"value": [self.min_x, self.min_y, 0, 0, 'IDLE', '无', 'transparent'], "symbolSize": 0, "itemStyle": {"opacity": 0}})

            # 图层组装
            scatter.add_yaxis("仓库", depot_data, symbol=self.icon_depot, symbol_size=[60, 45], label_opts=opts.LabelOpts(is_show=False),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if(params.data.symbolSize===0) return ''; return '<b>🏭 ' + params.name + '</b><br/><hr style=\"margin:5px 0;border:0;border-top:1px solid #444;\"/>' + params.value[2]; }")))

            scatter.add_yaxis("充电站", station_data, symbol=self.icon_station, symbol_size=[40, 70], label_opts=opts.LabelOpts(is_show=False),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #2ecc71; border-radius:6px; color:#F0F2F3; font-family:Microsoft YaHei;\"><b style=\"font-size:16px;\">🔋 ' + params.name + '</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>总充电槽位:</b> ' + v[2] + ' 个<br/><b>站内实况:</b> <span style=\"color:#00D2FF\">' + v[3] + '</span></div>'; }")))

            scatter.add_yaxis("常规待抢单", task_normal_data, symbol="diamond", symbol_size=20,
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '待接单 ' + params.value[4]; }"), color="#FF9900", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#FF9900"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #FF9900; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px;\">📦 ' + params.name + '</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>下单时间:</b> T+' + v[3] + ' min<br/><b>最晚期限:</b> T+' + v[5] + ' min<br/><b>货物重量:</b> <span style=\"color:#FF9900\">' + parseFloat(v[2]).toFixed(1) + ' kg</span></div>'; }")))

            scatter.add_yaxis("超时预警", task_dying_data, symbol="triangle", symbol_size=25,
                label_opts=opts.LabelOpts(is_show=True, position="bottom", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '🚨 危单 ' + params.value[4]; }"), color="#FF3333", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#FF3333"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode(f"function(params) {{ if (params.data.symbolSize === 0) return ''; var v = params.value; var timeLeft = Math.max(0, v[5] - {t}); return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #FF3333; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px; color:#FF3333\">🚨 ' + params.name + ' [濒临超时]</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>剩余存活期:</b> <span style=\"color:#FF3333; font-weight:bold; font-size:14px\">' + parseFloat(timeLeft).toFixed(1) + ' min</span><br/><b>所在坐标:</b> (' + parseFloat(v[0]).toFixed(1) + ', ' + parseFloat(v[1]).toFixed(1) + ')<br/><b>货物重量:</b> ' + parseFloat(v[2]).toFixed(1) + ' kg</div>'; }}")))

            scatter.add_yaxis("已被锁定", task_assigned_data, symbol="pin", symbol_size=25,
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '已被接单 ' + params.value[4]; }"), color="#00E676", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#00E676"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #00E676; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px;\">📦 ' + params.name + ' [运力已锁定]</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>下单时间:</b> T+' + v[3] + ' min<br/><b>所在坐标:</b> (' + parseFloat(v[0]).toFixed(1) + ', ' + parseFloat(v[1]).toFixed(1) + ')<br/><b>货物重量:</b> <span style=\"color:#00E676\">' + parseFloat(v[2]).toFixed(1) + ' kg</span></div>'; }")))

            scatter.add_yaxis("超时死单", task_dead_data, symbol="rect", symbol_size=15,
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter=JsCode("function(params){ return params.data.symbolSize === 0 ? '' : '死单 ' + params.value[4]; }"), color="#555555", font_weight="bold", font_size=12),
                itemstyle_opts=opts.ItemStyleOpts(color="#555555"),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.data.symbolSize === 0) return ''; var v = params.value; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid #555555; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px; color:#999999\">💀 ' + params.name + ' [调度失败]</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>死亡时间:</b> T+' + v[5] + ' min<br/><b>所在坐标:</b> (' + parseFloat(v[0]).toFixed(1) + ', ' + parseFloat(v[1]).toFixed(1) + ')<br/><b>损失重量:</b> ' + parseFloat(v[2]).toFixed(1) + ' kg</div>'; }")))

            scatter.add_yaxis("流星轨迹", tail_data_list, symbol="circle", label_opts=opts.LabelOpts(is_show=False), tooltip_opts=opts.TooltipOpts(is_show=False))

            scatter.add_yaxis("运力单元", v_data_list, symbol=self.icon_van, symbol_size=40, label_opts=opts.LabelOpts(is_show=False),
                tooltip_opts=opts.TooltipOpts(is_show=True, formatter=JsCode("function(params) { if (params.seriesName !== '运力单元') return params.name; var v = params.value; if (!v || v.length < 7) return ''; var c = v[6]; if (c === 'transparent' || params.data.symbolSize === 0) return ''; return '<div style=\"padding:10px; background:rgba(23,28,29,0.95); border:2px solid ' + c + '; border-radius:6px; color:#F0F2F3;\"><b style=\"font-size:16px;\">🚚 ' + params.name + '</b><br/><hr style=\"margin:8px 0; border:0; border-top:1px solid #444;\"/><b>当前状态:</b> <span style=\"color:#FDB338\">' + v[4] + '</span><br/><b>当前任务:</b> <span style=\"color:#00E676\">' + v[5] + '</span><br/><b>剩余电量:</b> ' + parseFloat(v[2]).toFixed(1) + '%<br/><b>当前载重:</b> ' + parseFloat(v[3]).toFixed(1) + ' kg</div>'; }")))

            # 【修复点：强化 Graph 设置，强制渲染底层微光白线】
            if self.nodes_data and self.links_data:
                road_graph = Graph()
                road_graph.add(
                    "底层路网拓扑",
                    nodes=self.nodes_data,
                    links=self.links_data,
                    coordinate_system="cartesian2d",
                    layout="none", # <--- 之前就是漏了这句致命参数！
                    is_layout_animation=False,
                    label_opts=opts.LabelOpts(is_show=False),
                    itemstyle_opts=opts.ItemStyleOpts(color="rgba(255, 255, 255, 0)"), # 节点隐藏
                    # 调高了白线的透明度和宽度，保证肉眼绝对可见！
                    linestyle_opts=opts.LineStyleOpts(color="rgba(255, 255, 255, 0.4)", width=1.5, type_="solid"),
                    tooltip_opts=opts.TooltipOpts(is_show=False)
                )
                scatter.overlap(road_graph)

            scatter.set_global_opts(
                xaxis_opts=opts.AxisOpts(type_="value", min_=self.min_x, max_=self.max_x, splitline_opts=opts.SplitLineOpts(is_show=True, linestyle_opts=opts.LineStyleOpts(color=self.C02_GRID, opacity=0.3)), axislabel_opts=opts.LabelOpts(is_show=False), axisline_opts=opts.AxisLineOpts(is_show=False), axistick_opts=opts.AxisTickOpts(is_show=False)),
                yaxis_opts=opts.AxisOpts(type_="value", min_=self.min_y, max_=self.max_y, splitline_opts=opts.SplitLineOpts(is_show=True, linestyle_opts=opts.LineStyleOpts(color=self.C02_GRID, opacity=0.3)), axislabel_opts=opts.LabelOpts(is_show=False), axisline_opts=opts.AxisLineOpts(is_show=False), axistick_opts=opts.AxisTickOpts(is_show=False)),
                title_opts=opts.TitleOpts(title="全息态势感知中心 - 雷达推演网", subtitle=f"算法引擎: {self.results.get('method', 'Dynamic')} | 仿真轴: T+{t}min", pos_left="20px", pos_top="2%", title_textstyle_opts=opts.TextStyleOpts(color=self.C03_TEXT, font_size=28, font_family="Microsoft YaHei", font_weight="bold"), subtitle_textstyle_opts=opts.TextStyleOpts(color=self.C04_HILITE, font_size=16)),
                legend_opts=opts.LegendOpts(is_show=True, pos_top="5%", pos_right="20px", textstyle_opts=opts.TextStyleOpts(color=self.C03_TEXT, font_size=14)),
                tooltip_opts=opts.TooltipOpts(is_show=True, trigger="item", padding=0, border_width=0)
            )

            tl.add(scatter, f"{t}min")

        tl.add_schema(is_auto_play=True, play_interval=250, is_loop_play=True, label_opts=opts.LabelOpts(color=self.C03_TEXT), itemstyle_opts=opts.ItemStyleOpts(color=self.C02_GRID), control_position="left", pos_bottom="15px", width="95%", pos_left="center")
        tl.render(save_path)

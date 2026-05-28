"""Display-only coordinate projection helpers for visualization layers."""

import math


class DisplayCoordinateProjector:
    """Project raw simulation coordinates to stable map display coordinates."""

    def __init__(self, node_positions, edge_pairs=None, side_offset=None):
        self.node_positions = self._normalize_positions(node_positions)
        self.edge_pairs = list(edge_pairs or [])
        self.segments = self._build_segments()

        xs = [point[0] for point in self.node_positions.values()]
        ys = [point[1] for point in self.node_positions.values()]
        if xs and ys:
            self.min_x, self.max_x = min(xs), max(xs)
            self.min_y, self.max_y = min(ys), max(ys)
        else:
            self.min_x, self.max_x = 0.0, 50.0
            self.min_y, self.max_y = 0.0, 50.0

        span = max(self.max_x - self.min_x, self.max_y - self.min_y, 1.0)
        self.side_offset = float(side_offset if side_offset is not None else max(0.35, min(1.0, span * 0.012)))
        self.outside_tolerance = max(0.5, span * 0.02)

    @classmethod
    def from_map_data(cls, map_data):
        node_positions = map_data.get("node_positions", {}) if isinstance(map_data, dict) else {}
        edge_pairs = []
        for edge in map_data.get("edges", []) if isinstance(map_data, dict) else []:
            if "u" in edge and "v" in edge:
                edge_pairs.append((edge["u"], edge["v"]))
        return cls(node_positions, edge_pairs)

    @staticmethod
    def graph_edge_pairs(graph_like):
        graph_obj = graph_like
        if hasattr(graph_like, "graph") and hasattr(graph_like.graph, "edges"):
            graph_obj = graph_like.graph
        elif hasattr(graph_like, "G") and hasattr(graph_like.G, "edges"):
            graph_obj = graph_like.G

        if not hasattr(graph_obj, "edges"):
            return []
        return list(graph_obj.edges())

    @staticmethod
    def _normalize_positions(node_positions):
        normalized = {}
        for node_id, coords in (node_positions or {}).items():
            if coords is None or len(coords) < 2:
                continue
            try:
                key = int(node_id)
            except Exception:
                key = node_id
            normalized[key] = (float(coords[0]), float(coords[1]))
        return normalized

    def _build_segments(self):
        segments = []
        for u, v in self.edge_pairs:
            try:
                u_key = int(u)
            except Exception:
                u_key = u
            try:
                v_key = int(v)
            except Exception:
                v_key = v
            if u_key in self.node_positions and v_key in self.node_positions:
                x1, y1 = self.node_positions[u_key]
                x2, y2 = self.node_positions[v_key]
                length_sq = (x2 - x1) ** 2 + (y2 - y1) ** 2
                if length_sq > 1e-9:
                    segments.append((x1, y1, x2, y2, length_sq))
        return segments

    def clamp(self, x, y):
        return (
            min(max(float(x), self.min_x), self.max_x),
            min(max(float(y), self.min_y), self.max_y),
        )

    def _is_outside(self, x, y):
        return (
            x < self.min_x - self.outside_tolerance
            or x > self.max_x + self.outside_tolerance
            or y < self.min_y - self.outside_tolerance
            or y > self.max_y + self.outside_tolerance
        )

    def _nearest_segment_projection(self, x, y):
        if not self.segments:
            return (*self.clamp(x, y), 0.0, 1.0, 0.0)

        best = None
        best_dist_sq = None
        for x1, y1, x2, y2, length_sq in self.segments:
            dx, dy = x2 - x1, y2 - y1
            t = ((x - x1) * dx + (y - y1) * dy) / length_sq
            t = min(1.0, max(0.0, t))
            px, py = x1 + t * dx, y1 + t * dy
            dist_sq = (x - px) ** 2 + (y - py) ** 2
            if best_dist_sq is None or dist_sq < best_dist_sq:
                best = (px, py, dx, dy)
                best_dist_sq = dist_sq
        return best

    def project_vehicle(self, x, y):
        x, y = float(x), float(y)
        if self._is_outside(x, y):
            px, py, _, _ = self._nearest_segment_projection(x, y)
            return self.clamp(px, py)
        return self.clamp(x, y)

    def snap_task_to_roadside(self, x, y, key=None):
        x, y = self.clamp(x, y)
        px, py, dx, dy = self._nearest_segment_projection(x, y)
        length = math.hypot(dx, dy)
        if length <= 1e-9:
            return self.clamp(px, py)

        nx, ny = -dy / length, dx / length
        side_seed = sum(ord(ch) for ch in str(key)) if key is not None else int(round(x * 17 + y * 31))
        side = 1 if side_seed % 2 == 0 else -1
        return self.clamp(px + side * nx * self.side_offset, py + side * ny * self.side_offset)

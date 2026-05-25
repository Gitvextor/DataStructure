import os
import sys
from typing import Dict


CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)

from integration_common import ensure_integration_dirs, resolve_fixed_map_path
import config
from models.graph import CityGraph


DEFAULT_MAP_SPECS: Dict[str, Dict] = {
    "small": {
        "city_size": 42.0,
        "num_road_nodes": 16,
        "graph_neighbor_k": 3,
        "one_way_street_count": 2,
        "random_seed": 101,
    },
    "medium": {
        "city_size": 50.0,
        "num_road_nodes": 24,
        "graph_neighbor_k": 4,
        "one_way_street_count": 3,
        "random_seed": 202,
    },
    "large": {
        "city_size": 70.0,
        "num_road_nodes": 40,
        "graph_neighbor_k": 4,
        "one_way_street_count": 6,
        "random_seed": 303,
    },
}


def _generate_graph(scale: str) -> CityGraph:
    spec = DEFAULT_MAP_SPECS[scale]
    graph = CityGraph(
        city_size=spec["city_size"],
        random_seed=spec["random_seed"],
        num_road_nodes=spec["num_road_nodes"],
        graph_neighbor_k=spec["graph_neighbor_k"],
        one_way_street_count=spec["one_way_street_count"],
    )
    graph.add_charging_stations(config.SCALES[scale]["num_stations"])
    # 小白说明：
    # 插头数是公平性参数，不是算法逻辑。
    # small 地图站点少、车也少，所以每个普通充电站给 2 个插头；
    # medium / large 车更多，保留 8 个插头，避免排队成为主要瓶颈。
    station_slots = int(config.SCALES[scale].get("station_slots", config.DEFAULT_NUM_SLOTS))
    for detail in graph.station_details.values():
        if detail.get("type") == "RS":
            detail["num_slots"] = station_slots
    return graph


def prepare_fixed_maps(force: bool = False):
    ensure_integration_dirs()
    for scale in ("small", "medium", "large"):
        target_path = resolve_fixed_map_path(scale)
        if os.path.exists(target_path) and not force:
            continue
        graph = _generate_graph(scale)
        graph.save_to_json(target_path)
        print(f"[FixedMap] saved {scale}: {target_path}")


if __name__ == "__main__":
    prepare_fixed_maps(force=True)

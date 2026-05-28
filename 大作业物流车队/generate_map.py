"""
generate_map.py - 运行一次生成地图，换地图就改 RANDOM_SEED 重新跑
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
import config
from models.graph import CityGraph

SAVE_PATH = os.path.join(os.path.dirname(__file__), "models", "map_config.json")
RANDOM_SEED = 42
NUM_STATIONS = config.SCALES['medium']['num_stations']
CITY_SIZE = 50.0

def main():
    os.makedirs(os.path.dirname(SAVE_PATH), exist_ok=True)
    
    g = CityGraph(city_size=CITY_SIZE, random_seed=RANDOM_SEED)
    g.add_charging_stations(NUM_STATIONS)
    
    # 只保存固定节点（depot + 充电站），不含任务点
    fixed_nodes = set([g.depot_id] + g.station_ids)
    
    nodes_data = {}
    for nid in fixed_nodes:
        nodes_data[str(nid)] = {
            'pos': list(g.node_positions[nid]),
            'attrs': dict(g.graph.nodes[nid])
        }
    
    edges_data = []
    for u, v, data in g.graph.edges(data=True):
        if u in fixed_nodes and v in fixed_nodes:
            edges_data.append({
                'u': u, 'v': v,
                'distance': data.get('distance', 0),
                'base_travel_time': data.get('base_travel_time', 0),
                'travel_time': data.get('travel_time', 0),
                'road_level': data.get('road_level', 'normal'),
                'normal_congestion_coefficient': data.get('normal_congestion_coefficient', 1.0)
            })
    
    map_data = {
        'city_size': CITY_SIZE,
        'random_seed': RANDOM_SEED,
        'depot_id': g.depot_id,
        'station_ids': g.station_ids,
        'next_node_id': g.next_node_id,
        'one_way_edges': g.one_way_edges,
        'station_details': {str(k): v for k, v in g.station_details.items()},
        'nodes': nodes_data,
        'edges': edges_data,
    }
    
    with open(SAVE_PATH, 'w', encoding='utf-8') as f:
        json.dump(map_data, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 地图已保存: {SAVE_PATH}")
    print(f"   depot={g.depot_id}, 充电站={len(g.station_ids)}个, seed={RANDOM_SEED}")

if __name__ == '__main__':
    main()
import argparse
import os
import sys
import time
from typing import Dict, List

from stable_baselines3 import PPO


CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)

from integration_common import (
    ANIMATION_OUTPUT_DIR,
    ensure_integration_dirs,
    resolve_animation_path,
    resolve_fixed_map_path,
    resolve_result_path,
    resolve_runtime_path,
    save_json,
    to_project_relative_path,
)
from fixed_map_manager import prepare_fixed_maps
import config
from rl_env3 import LogisticsEnv
from simulation.engine import SimulationEngine
from scenario_manager import (
    BATTERY_PROFILES,
    ensure_scenario,
    load_scenario,
    resolve_dynamic_scenario_result_path,
)
try:
    from visualization.dynamic_visualizer import DynamicCityVisualizer
    DYNAMIC_VIS_READY = True
except ModuleNotFoundError:
    DynamicCityVisualizer = None
    DYNAMIC_VIS_READY = False


def _resolve_best_model_path() -> str:
    # 小白说明：
    # UI 不直接训练/加载 MARL 模型，它只读取这里导出的结果文件。
    # 因此这里的候选顺序就是“MARL-PPO 导出时实际优先使用哪个模型”。
    # parameter_tuned 是按当前 83 维观测环境重新训练出的模型，可避免旧 zip
    # 里保存的历史绝对路径/自定义类在 Windows 上触发原生崩溃。
    candidates = [
        os.path.join(ROOT_DIR, "models", "rl_marl_scheduler_v1_parameter_tuned.zip"),
        os.path.join(CURRENT_DIR, "models", "rl_marl_scheduler_v1_best_recommended.zip"),
        os.path.join(CURRENT_DIR, "models", "best", "rl_marl_scheduler_v1_best_recommended.zip"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]


BEST_MODEL_PATH = _resolve_best_model_path()


# 小白说明：
# 超启发式会在多个底层启发式之间做选择，计算更重，也更容易在任务潮汐太密
# 的时候把车队卡在保守选择里。这里不改算法，只给它单独配置一个较温和的
# 任务到达率；NEAREST / MAX_WEIGHT / REGRET 仍使用全局 TASK_GENERATION_RATE。
METHOD_TASK_GENERATION_RATE = {
    "HYPER_HEURISTIC": 0.12,
}


def _task_results(tasks, graph=None) -> List[Dict]:
    public_tasks = [task for task in tasks if getattr(task, "parent_id", None) is None]
    rows = []
    for task in public_tasks:
        location_node = int(task.location_node)
        location_coords = None
        if graph is not None:
            # 小白说明：
            # MARL/动态仿真里的任务节点是运行时临时加到图上的，lastMap 只保存固定道路/仓库/充电站。
            # 因此导出结果时必须把任务真实坐标一起写进 JSON，否则 UI 回放时只能看到一个异常占位点。
            raw_coords = getattr(graph, "node_positions", {}).get(location_node)
            if raw_coords is not None and len(raw_coords) >= 2:
                location_coords = [float(raw_coords[0]), float(raw_coords[1])]

        rows.append(
            {
                "task_id": str(task.id),
                "status": task.status.value,
                "weight": float(task.weight),
                "generation_time": float(task.generation_time),
                "deadline": float(task.deadline),
                "location_node": location_node,
                "location_coords": location_coords,
                "assigned_vehicle": None if task.assigned_vehicle is None else int(task.assigned_vehicle),
                "completion_time": None if task.completion_time is None else float(task.completion_time),
                "delay": float(getattr(task, "delay", 0.0)),
                "early_completion": float(getattr(task, "early_completion", 0.0)),
            }
        )
    return rows


def _vehicle_routes(vehicles) -> Dict[str, List[int]]:
    return {str(vehicle.id): [int(node) for node in vehicle.route_history] for vehicle in vehicles}


def _station_snapshot(engine) -> List[Dict]:
    rows = []
    for node_id, station in engine.stations.items():
        info = engine.graph.get_station_info(node_id) or {}
        rows.append(
            {
                "node_id": int(node_id),
                "type": info.get("type", station.type.name),
                "load_factor": float(station.get_load_factor(engine.current_time)),
                "waiting_time": float(station.get_waiting_time(engine.current_time)),
            }
        )
    return rows


def _normalize_dynamic_result(method: str, scale: str, map_path: str, runtime: float, engine, metrics: Dict) -> Dict:
    return {
        "method": method,
        "scale": scale,
        "map_path": to_project_relative_path(map_path),
        "runtime": float(runtime),
        "completion_rate": float(metrics.get("completion_rate", 0.0)),
        "total_cost": float(metrics.get("total_cost", 0.0)),
        "completed_tasks": int(metrics.get("completed_tasks", 0)),
        "failed_tasks": int(metrics.get("failed_tasks", 0)),
        "pending_tasks": int(metrics.get("pending_tasks", 0)),
        "total_distance": float(metrics.get("total_distance", 0.0)),
        "delay_cost": float(metrics.get("delay_penalty", 0.0)),
        "charging_cost": float(metrics.get("charging_cost", 0.0)),
        "distance_cost": float(metrics.get("distance_cost", 0.0)),
        "failure_penalty": float(metrics.get("failure_penalty", 0.0)),
        "vehicle_routes": _vehicle_routes(engine.vehicles),
        "task_results": _task_results(engine.all_tasks, engine.graph),
        "history": engine.history,
        "station_snapshot": _station_snapshot(engine),
    }


def _maybe_render_dynamic_animation(method: str, scale: str, engine, payload: Dict, scenario_id: str = None):
    if not DYNAMIC_VIS_READY or method == "GUROBI":
        return None
    if scenario_id:
        method_key = "marl_ppo" if method == "MARL-PPO" else method.lower()
        animation_path = os.path.join(ANIMATION_OUTPUT_DIR, f"{method_key}_{scenario_id}_dynamic.html")
    else:
        animation_path = resolve_animation_path(method, scale)
    try:
        visualizer = DynamicCityVisualizer(engine, payload)
        visualizer.render_dynamic_report(animation_path)
        return to_project_relative_path(animation_path)
    except Exception as exc:
        print(f"[Warn] animation skipped for {method} {scale}: {exc}")
        return None


def run_heuristic(scale: str, strategy: str, seed: int = None) -> str:
    map_path = resolve_fixed_map_path(scale)
    scale_config = config.SCALES[scale]
    seed = config.RANDOM_SEED if seed is None else seed

    engine = SimulationEngine(
        num_vehicles=scale_config["num_vehicles"],
        num_stations=scale_config["num_stations"],
        duration=scale_config["duration"],
        random_seed=seed,
        task_generation_rate=METHOD_TASK_GENERATION_RATE.get(strategy),
        map_path=map_path,
    )
    start = time.time()
    metrics = engine.run(strategy=strategy, verbose=False)
    runtime = time.time() - start
    payload = _normalize_dynamic_result(strategy, scale, map_path, runtime, engine, metrics)
    payload["animation_path"] = _maybe_render_dynamic_animation(strategy, scale, engine, payload)
    output_path = resolve_result_path(strategy, scale)
    save_json(payload, output_path)
    print(f"[Dynamic] {strategy} {scale} -> {output_path}")
    return output_path


def _copy_scenario_metadata(payload: Dict, scenario_payload: Dict):
    if not scenario_payload:
        return
    for key in (
        "scenario_id",
        "suite",
        "scale",
        "seed",
        "map_path",
        "duration",
        "num_vehicles",
        "max_battery",
        "max_capacity",
        "consumption_rate",
        "task_count",
    ):
        payload[key] = scenario_payload.get(key)


def run_marl(
    scale: str,
    model_path: str = BEST_MODEL_PATH,
    seed: int = None,
    scenario_path: str = None,
) -> str:
    scenario_payload = load_scenario(scenario_path) if scenario_path else None
    if scenario_payload:
        scale = scenario_payload.get("scale", scale)
        map_path = resolve_runtime_path(scenario_payload.get("map_path"))
    else:
        map_path = resolve_fixed_map_path(scale)
    seed = config.RANDOM_SEED if seed is None else seed
    env = LogisticsEnv(scale=scale, map_path=map_path, scenario_path=scenario_path)
    model = PPO.load(model_path, device="cpu")

    start = time.time()
    obs, _ = env.reset(seed=seed)
    done = False
    truncated = False
    while not (done or truncated):
        action, _ = model.predict(obs, deterministic=True)
        obs, _, done, truncated, _ = env.step(action)
    runtime = time.time() - start

    engine = env.engine
    metrics = env.last_public_metrics
    payload = _normalize_dynamic_result("MARL-PPO", scale, map_path, runtime, engine, metrics)
    _copy_scenario_metadata(payload, getattr(engine, "scenario_payload", None))
    scenario_id = payload.get("scenario_id")
    payload["animation_path"] = _maybe_render_dynamic_animation("MARL-PPO", scale, engine, payload, scenario_id=scenario_id)
    output_path = (
        resolve_dynamic_scenario_result_path("MARL-PPO", scenario_id)
        if scenario_id
        else resolve_result_path("MARL-PPO", scale)
    )
    save_json(payload, output_path)
    label = scenario_id or scale
    print(f"[MARL] {label} -> {output_path}")
    env.close()
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Export fixed-map heuristic and MARL results.")
    parser.add_argument("--scales", nargs="+", default=["small", "medium", "large"])
    parser.add_argument(
        "--methods",
        nargs="+",
        default=["NEAREST", "MAX_WEIGHT", "REGRET", "META_HEURISTIC", "HYPER_HEURISTIC", "MARL-PPO"],
    )
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED)
    parser.add_argument("--force-maps", action="store_true")
    parser.add_argument("--scenario-path", default=None, help="Run MARL-PPO on one frozen scenario JSON.")
    parser.add_argument("--scenario-suite", choices=["standard", "light"], default=None)
    parser.add_argument("--scenario-profile", choices=list(BATTERY_PROFILES.keys()), default=None)
    args = parser.parse_args()

    ensure_integration_dirs()
    prepare_fixed_maps(force=args.force_maps)

    for scale in args.scales:
        for method in args.methods:
            if method == "MARL-PPO":
                scenario_path = args.scenario_path
                if args.scenario_suite and args.scenario_profile:
                    scenario_path = ensure_scenario(
                        scale,
                        args.scenario_suite,
                        BATTERY_PROFILES[args.scenario_profile][scale],
                        seed=args.seed,
                    )
                run_marl(scale, seed=args.seed, scenario_path=scenario_path)
            else:
                run_heuristic(scale, method, seed=args.seed)


if __name__ == "__main__":
    main()

import json
import os
from typing import Dict

from path_utils import get_resource_path, normalize_resource_path, to_relative_path


ROOT_DIR = get_resource_path(".", __file__)
LAST_MAP_DIR = os.path.join(ROOT_DIR, "lastMap")
RESULT_OUTPUT_DIR = os.path.join(ROOT_DIR, "resultOutput")
DYNAMIC_OUTPUT_DIR = os.path.join(RESULT_OUTPUT_DIR, "dynamic")
MARL_OUTPUT_DIR = os.path.join(RESULT_OUTPUT_DIR, "marl")
ANIMATION_OUTPUT_DIR = os.path.join(RESULT_OUTPUT_DIR, "animation")
GUROBI_OUTPUT_DIR = os.path.join(ROOT_DIR, "gurobiOutput")
REPORT_OUTPUT_DIR = os.path.join(ROOT_DIR, "integration_reports")
SCENARIO_DIR = os.path.join(ROOT_DIR, "scenarios")


FIXED_MAP_FILES = {
    "small": os.path.join(LAST_MAP_DIR, "map_small_fixed.json"),
    "medium": os.path.join(LAST_MAP_DIR, "map_medium_fixed.json"),
    "large": os.path.join(LAST_MAP_DIR, "map_large_fixed.json"),
}


METHOD_FILE_KEYS = {
    "NEAREST": "nearest",
    "MAX_WEIGHT": "max_weight",
    "REGRET": "regret",
    "META_HEURISTIC": "meta_heuristic",
    "HYPER_HEURISTIC": "hyper_heuristic",
    "MARL-PPO": "marl_ppo",
    "GUROBI": "gurobi",
}


def ensure_integration_dirs():
    for path in (
        LAST_MAP_DIR,
        RESULT_OUTPUT_DIR,
        DYNAMIC_OUTPUT_DIR,
        MARL_OUTPUT_DIR,
        ANIMATION_OUTPUT_DIR,
        GUROBI_OUTPUT_DIR,
        REPORT_OUTPUT_DIR,
        SCENARIO_DIR,
    ):
        os.makedirs(path, exist_ok=True)


def resolve_fixed_map_path(scale: str) -> str:
    if scale not in FIXED_MAP_FILES:
        raise KeyError(f"Unknown scale: {scale}")
    return FIXED_MAP_FILES[scale]


def resolve_result_path(method: str, scale: str) -> str:
    method_key = METHOD_FILE_KEYS.get(method, method.lower().replace(" ", "_"))
    if method == "GUROBI":
        return os.path.join(GUROBI_OUTPUT_DIR, f"gurobi_{scale}_result.json")
    if method == "MARL-PPO":
        return os.path.join(MARL_OUTPUT_DIR, f"marl_{scale}_result.json")
    return os.path.join(DYNAMIC_OUTPUT_DIR, f"{method_key}_{scale}_result.json")


def resolve_animation_path(method: str, scale: str) -> str:
    method_key = METHOD_FILE_KEYS.get(method, method.lower().replace(" ", "_"))
    return os.path.join(ANIMATION_OUTPUT_DIR, f"{method_key}_{scale}_dynamic.html")


def resolve_runtime_path(path: str) -> str:
    return normalize_resource_path(path, anchor_file=__file__)


def to_project_relative_path(path: str) -> str:
    return to_relative_path(path, anchor_file=__file__)


def save_json(payload: Dict, path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)


def load_json(path: str) -> Dict:
    with open(resolve_runtime_path(path), "r", encoding="utf-8") as file:
        return json.load(file)

"""
Evaluate a trained PPO scheduler on unfamiliar maps.

Usage examples:

1. Evaluate on three held-out map profiles:
   python evaluate_unseen_maps.py --model models\\rl_marl_scheduler_v1_best_recommended.zip

2. Evaluate on a specific external map JSON:
   python evaluate_unseen_maps.py --model models\\rl_marl_scheduler_v1_best_recommended.zip --map-path models\\map_config.json

The script does not train.  It is a pure generalization test.
"""

from __future__ import annotations

import argparse
import json
from typing import Dict, List

import numpy as np
from stable_baselines3 import PPO

import config
from rl_env3 import LogisticsEnv
from train_rl3_v4 import check_device


def evaluate_model(
    model: PPO,
    scale: str,
    episodes: int,
    map_profile: str = "default",
    map_path: str = None,
) -> Dict[str, float]:
    rewards: List[float] = []
    completion_rates: List[float] = []
    completed_tasks: List[int] = []
    failed_tasks: List[int] = []

    for seed_offset in range(episodes):
        env = LogisticsEnv(scale=scale, map_profile=map_profile, map_path=map_path)
        obs, _ = env.reset(seed=config.RANDOM_SEED + 50_000 + seed_offset * 31)
        done = False
        truncated = False
        episode_reward = 0.0
        info = {}
        while not (done or truncated):
            action, _ = model.predict(obs, deterministic=True)
            obs, reward, done, truncated, info = env.step(action)
            episode_reward += reward
        rewards.append(episode_reward)
        completion_rates.append(info.get("completion_rate", 0.0))
        completed_tasks.append(info.get("completed_tasks", 0))
        failed_tasks.append(info.get("failed_tasks", 0))

    return {
        "reward_mean": float(np.mean(rewards)),
        "reward_std": float(np.std(rewards)),
        "completion_rate_mean": float(np.mean(completion_rates)),
        "completed_tasks_mean": float(np.mean(completed_tasks)),
        "failed_tasks_mean": float(np.mean(failed_tasks)),
    }


def parse_args():
    parser = argparse.ArgumentParser(description="Evaluate PPO policy on held-out unfamiliar maps.")
    parser.add_argument("--model", type=str, default="models\\rl_marl_scheduler_v1_best_recommended.zip")
    parser.add_argument("--episodes", type=int, default=3)
    parser.add_argument("--scale", type=str, default="large", choices=["small", "medium", "large", "all"])
    parser.add_argument("--map-path", type=str, default="", help="Optional external CityGraph JSON.")
    parser.add_argument(
        "--profiles",
        type=str,
        default="wide_sparse,dense_core,long_corridor",
        help="Comma-separated held-out MAP_PROFILES used when --map-path is empty.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    device = check_device()
    model = PPO.load(args.model, device=device)

    scales = ["small", "medium", "large"] if args.scale == "all" else [args.scale]
    result = {}

    if args.map_path:
        for scale in scales:
            key = f"external:{args.map_path}:{scale}"
            result[key] = evaluate_model(model, scale, args.episodes, map_path=args.map_path)
    else:
        profiles = [item.strip() for item in args.profiles.split(",") if item.strip()]
        for profile in profiles:
            for scale in scales:
                key = f"{profile}:{scale}"
                result[key] = evaluate_model(model, scale, args.episodes, map_profile=profile)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

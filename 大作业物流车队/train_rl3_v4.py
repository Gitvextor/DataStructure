"""
Train the parameter-sharing multi-agent PPO policy.

This file is the main training entry used by the team.  It keeps the public
command-line interface simple, but the internals are written with two goals:

1. preserve compatibility with the rest of the project and previous handoff;
2. keep the policy transferable to unseen random maps instead of memorizing
   one fixed city graph.

The main transferability tricks are:
- every episode rebuilds a new random graph;
- the policy never consumes absolute node ids;
- candidate tasks / stations are encoded as graph-derived feature sets.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List

import numpy as np
import torch
import torch.nn as nn
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CallbackList
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecMonitor

import config
from rl_env3 import LogisticsEnv


class FleetFeatureExtractor(BaseFeaturesExtractor):
    """
    Encode global state, current vehicle, task candidates and station candidates
    separately before fusing them.

    This is intentionally not a CNN.  Our input is not an image; it is a
    structured scheduling state made of several semantically different blocks:
    global fleet status, one active vehicle, candidate tasks, candidate
    charging stations, and an action mask.

    Encoding these blocks independently helps the network reuse the same logic
    across different maps and different fleet scales.
    """

    def __init__(self, observation_space, features_dim: int = 256):
        super().__init__(observation_space, features_dim)
        top_tasks = config.RL_TOP_TASKS
        top_stations = config.RL_TOP_STATIONS

        self.global_dim = 10
        self.vehicle_dim = 10
        self.task_feat_dim = 7
        self.station_feat_dim = 6
        self.action_mask_dim = 1 + top_tasks + top_stations + 1
        self.top_tasks = top_tasks
        self.top_stations = top_stations

        self.global_encoder = nn.Sequential(
            nn.Linear(self.global_dim + self.vehicle_dim, 64),
            nn.ReLU(),
            nn.Linear(64, 64),
            nn.ReLU(),
        )
        self.task_encoder = nn.Sequential(
            nn.Linear(self.task_feat_dim, 32),
            nn.ReLU(),
            nn.Linear(32, 32),
            nn.ReLU(),
        )
        self.station_encoder = nn.Sequential(
            nn.Linear(self.station_feat_dim, 24),
            nn.ReLU(),
            nn.Linear(24, 24),
            nn.ReLU(),
        )
        self.fusion = nn.Sequential(
            nn.Linear(64 + 32 + 24 + self.action_mask_dim, 256),
            nn.ReLU(),
            nn.Linear(256, features_dim),
            nn.ReLU(),
        )

    def forward(self, observations: torch.Tensor) -> torch.Tensor:
        # The observation is a flat vector for Gym/SB3 compatibility.  We split
        # it back into semantic blocks here so each block can use a dedicated
        # encoder instead of forcing one MLP to untangle everything at once.
        idx = 0
        global_part = observations[:, idx : idx + self.global_dim]
        idx += self.global_dim
        vehicle_part = observations[:, idx : idx + self.vehicle_dim]
        idx += self.vehicle_dim

        task_width = self.top_tasks * self.task_feat_dim
        task_part = observations[:, idx : idx + task_width]
        idx += task_width
        station_width = self.top_stations * self.station_feat_dim
        station_part = observations[:, idx : idx + station_width]
        idx += station_width
        action_mask = observations[:, idx : idx + self.action_mask_dim]

        gv = torch.cat([global_part, vehicle_part], dim=1)
        gv_encoded = self.global_encoder(gv)

        # Candidate sets are pooled with max-pooling so the downstream policy
        # focuses on the strongest available opportunity / risk signal instead
        # of overfitting to a fixed candidate order.
        task_part = task_part.view(-1, self.top_tasks, self.task_feat_dim)
        task_encoded = self.task_encoder(task_part)
        task_pooled = task_encoded.max(dim=1).values

        station_part = station_part.view(-1, self.top_stations, self.station_feat_dim)
        station_encoded = self.station_encoder(station_part)
        station_pooled = station_encoded.max(dim=1).values

        fused = torch.cat([gv_encoded, task_pooled, station_pooled, action_mask], dim=1)
        return self.fusion(fused)


class AttentionFleetFeatureExtractor(BaseFeaturesExtractor):
    """
    Attention-based encoder for map-transfer experiments.

    The original extractor uses max-pooling over candidate tasks and stations.
    That is stable, but it can lose relational information such as "this task
    is attractive only if this station is nearby".  Attention lets the active
    vehicle query all candidate task/station tokens and learn which candidates
    matter under the current global context.

    This is intentionally lighter than a full GNN so the project can keep the
    same Gym/SB3/PPO interface.
    """

    def __init__(self, observation_space, features_dim: int = 256):
        super().__init__(observation_space, features_dim)
        top_tasks = config.RL_TOP_TASKS
        top_stations = config.RL_TOP_STATIONS

        self.global_dim = 10
        self.vehicle_dim = 10
        self.task_feat_dim = 7
        self.station_feat_dim = 6
        self.action_mask_dim = 1 + top_tasks + top_stations + 1
        self.top_tasks = top_tasks
        self.top_stations = top_stations
        self.embed_dim = 64

        self.context_encoder = nn.Sequential(
            nn.Linear(self.global_dim + self.vehicle_dim, self.embed_dim),
            nn.ReLU(),
            nn.Linear(self.embed_dim, self.embed_dim),
            nn.ReLU(),
        )
        self.task_token = nn.Sequential(
            nn.Linear(self.task_feat_dim, self.embed_dim),
            nn.ReLU(),
            nn.Linear(self.embed_dim, self.embed_dim),
        )
        self.station_token = nn.Sequential(
            nn.Linear(self.station_feat_dim, self.embed_dim),
            nn.ReLU(),
            nn.Linear(self.embed_dim, self.embed_dim),
        )
        self.attention = nn.MultiheadAttention(
            embed_dim=self.embed_dim,
            num_heads=4,
            batch_first=True,
        )
        self.fusion = nn.Sequential(
            nn.Linear(self.embed_dim * 2 + self.action_mask_dim, 256),
            nn.ReLU(),
            nn.Linear(256, features_dim),
            nn.ReLU(),
        )

    def forward(self, observations: torch.Tensor) -> torch.Tensor:
        idx = 0
        global_part = observations[:, idx : idx + self.global_dim]
        idx += self.global_dim
        vehicle_part = observations[:, idx : idx + self.vehicle_dim]
        idx += self.vehicle_dim

        task_width = self.top_tasks * self.task_feat_dim
        task_part = observations[:, idx : idx + task_width]
        idx += task_width
        station_width = self.top_stations * self.station_feat_dim
        station_part = observations[:, idx : idx + station_width]
        idx += station_width
        action_mask = observations[:, idx : idx + self.action_mask_dim]

        context = self.context_encoder(torch.cat([global_part, vehicle_part], dim=1))
        query = context.unsqueeze(1)

        task_tokens = self.task_token(task_part.view(-1, self.top_tasks, self.task_feat_dim))
        station_tokens = self.station_token(station_part.view(-1, self.top_stations, self.station_feat_dim))
        candidate_tokens = torch.cat([task_tokens, station_tokens], dim=1)

        attended, _ = self.attention(query, candidate_tokens, candidate_tokens)
        fused = torch.cat([context, attended.squeeze(1), action_mask], dim=1)
        return self.fusion(fused)


class MetricsCallback(BaseCallback):
    """Print lightweight training metrics gathered from environment infos."""

    def __init__(self, check_freq: int = 500, verbose: int = 0):
        super().__init__(verbose)
        self.check_freq = check_freq

    def _on_step(self) -> bool:
        if self.num_timesteps % self.check_freq == 0:
            infos = self.locals.get("infos", [])
            completed = [info.get("completed_tasks", 0) for info in infos if "completed_tasks" in info]
            failed = [info.get("failed_tasks", 0) for info in infos if "failed_tasks" in info]
            pending = [info.get("pending_tasks", 0) for info in infos if "pending_tasks" in info]
            completion = [info.get("completion_rate", 0.0) for info in infos if "completion_rate" in info]
            print("\n" + "=" * 60)
            print(f"[MARL PPO] timesteps={self.num_timesteps}")
            if completion:
                print(f"completion_rate_mean={np.mean(completion):.2f}%")
            if completed:
                print(f"completed_tasks_mean={np.mean(completed):.2f}")
            if failed:
                print(f"failed_tasks_mean={np.mean(failed):.2f}")
            if pending:
                print(f"pending_tasks_mean={np.mean(pending):.2f}")
            print("=" * 60 + "\n")
        return True


class SaveEveryNStepsCallback(BaseCallback):
    """
    Periodically save checkpoints.

    The previous save logic occasionally failed at the end of long continuation
    runs on Windows.  A failed checkpoint should not destroy the whole training
    job, so this callback now uses:
    - normalized absolute paths;
    - parent directory creation up front;
    - a fallback timestamped filename;
    - exception handling that reports the issue but keeps training alive.
    """

    def __init__(self, save_freq: int, save_path: str, verbose: int = 0):
        super().__init__(verbose)
        self.save_freq = save_freq
        self.save_path = Path(save_path).expanduser().resolve()
        self.save_path.parent.mkdir(parents=True, exist_ok=True)

    def _checkpoint_target(self, suffix: str) -> Path:
        return self.save_path.parent / f"{self.save_path.name}_{suffix}.zip"

    def _safe_save(self, target: Path):
        try:
            self.model.save(str(target))
            print(f"checkpoint_saved={target}")
        except OSError as exc:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            fallback = self._checkpoint_target(f"{target.stem.split('_')[-1]}_{timestamp}")
            try:
                self.model.save(str(fallback))
                print(f"checkpoint_saved_fallback={fallback}")
                print(f"checkpoint_original_path_failed={target} ({type(exc).__name__}: {exc})")
            except OSError as fallback_exc:
                print(
                    "checkpoint_save_failed="
                    f"{target} ({type(exc).__name__}: {exc}); "
                    f"fallback_failed={fallback} ({type(fallback_exc).__name__}: {fallback_exc})"
                )

    def _on_step(self) -> bool:
        if self.num_timesteps % self.save_freq == 0:
            self._safe_save(self._checkpoint_target(str(self.num_timesteps)))
        return True


def check_device() -> str:
    """Prefer CUDA when available so long runs can use the user's GPU."""
    if torch.cuda.is_available():
        print(f"Detected GPU: {torch.cuda.get_device_name(0)}")
        return "cuda"
    print("No GPU detected, using CPU.")
    return "cpu"


def linear_schedule(initial_value: float, final_ratio: float = 0.2) -> Callable[[float], float]:
    """
    Linearly decay the learning rate.

    We do not decay all the way to zero because continuation training benefits
    from keeping a small but non-zero step size near the end.
    """

    def func(progress_remaining: float) -> float:
        return initial_value * (final_ratio + (1.0 - final_ratio) * progress_remaining)

    return func


def has_tensorboard() -> bool:
    return importlib.util.find_spec("tensorboard") is not None


def make_env(scale: str, base_seed: int, rank: int, map_profile: str = "default"):
    def _init():
        # Each vectorized environment gets a distinct seed so we see more map
        # and task diversity during one PPO rollout.
        env = LogisticsEnv(scale=scale, map_profile=map_profile)
        env.reset(seed=base_seed + rank * 9973)
        return env

    return _init


def resolve_scale_mix(mix: str, num_envs: int) -> List[str]:
    presets = {
        "balanced": ["small", "medium", "large", "medium"],
        "small_focus": ["small", "small", "medium", "large"],
        "curriculum": ["small", "small", "small", "medium"],
        "small_recovery": ["small", "small", "medium", "medium"],
    }
    scales = presets.get(mix, presets["balanced"])
    if num_envs <= len(scales):
        return scales[:num_envs]
    while len(scales) < num_envs:
        scales.extend(presets.get(mix, presets["balanced"]))
    return scales[:num_envs]


def resolve_map_profile_mix(mix: str, num_envs: int) -> List[str]:
    presets = {
        "default": ["default"],
        "robust": ["default", "wide_sparse", "dense_core", "long_corridor"],
        "unseen_focus": ["wide_sparse", "dense_core", "long_corridor", "default"],
    }
    profiles = list(presets.get(mix, presets["default"]))
    while len(profiles) < num_envs:
        profiles.extend(presets.get(mix, presets["default"]))
    return profiles[:num_envs]


def build_env(
    num_envs: int = 4,
    base_seed: int = config.RANDOM_SEED,
    scale_mix: str = "balanced",
    map_profile_mix: str = "default",
):
    """
    Build a vectorized environment.

    We try subprocess parallelism first for speed.  On some Windows setups this
    is unavailable, so we gracefully fall back to DummyVecEnv instead of
    failing the whole experiment.
    """

    scales = resolve_scale_mix(scale_mix, num_envs)
    map_profiles = resolve_map_profile_mix(map_profile_mix, num_envs)
    env_fns = [
        make_env(scale, base_seed, idx, map_profile=map_profiles[idx])
        for idx, scale in enumerate(scales)
    ]
    try:
        vec_env = SubprocVecEnv(env_fns, start_method="spawn")
        print(f"Using SubprocVecEnv for parallel multi-map training. scales={scales}, map_profiles={map_profiles}")
    except Exception as exc:
        print(
            f"SubprocVecEnv unavailable ({type(exc).__name__}: {exc}). "
            f"Falling back to DummyVecEnv. scales={scales}, map_profiles={map_profiles}"
        )
        vec_env = DummyVecEnv(env_fns)
    return VecMonitor(vec_env)


def evaluate(model: PPO, episodes_per_scale: int = 3) -> Dict[str, Dict[str, float]]:
    """Run a lightweight evaluation sweep on small / medium / large maps."""
    summary = {}
    for scale in ("small", "medium", "large"):
        rewards = []
        completion_rates = []
        for seed_offset in range(episodes_per_scale):
            env = LogisticsEnv(scale=scale)
            obs, _ = env.reset(seed=config.RANDOM_SEED + 10_000 + seed_offset)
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
        summary[scale] = {
            "reward_mean": float(np.mean(rewards)),
            "reward_std": float(np.std(rewards)),
            "completion_rate_mean": float(np.mean(completion_rates)),
        }
    return summary


def print_evaluation(summary: Dict[str, Dict[str, float]]):
    print("\n" + "=" * 60)
    print("Evaluation Across Seen/Unseen Random Maps")
    for scale, metrics in summary.items():
        print(
            f"{scale}: reward_mean={metrics['reward_mean']:.2f}, "
            f"reward_std={metrics['reward_std']:.2f}, "
            f"completion_rate_mean={metrics['completion_rate_mean']:.2f}%"
        )
    print("=" * 60 + "\n")


def configure_loaded_model(
    model: PPO,
    learning_rate: float,
    lr_final_ratio: float,
):
    """
    Re-attach the desired learning-rate schedule after `PPO.load`.

    When SB3 loads a model, it restores optimizer state and internal counters.
    We still explicitly refresh the schedule here so continuation runs can use
    a smaller and more stable learning rate than the original base training.
    """

    model.learning_rate = linear_schedule(learning_rate, final_ratio=lr_final_ratio)
    model._setup_lr_schedule()
    for optimizer in [model.policy.optimizer]:
        for group in optimizer.param_groups:
            group["lr"] = model.lr_schedule(1.0)


def save_final_model(model: PPO, save_path: str):
    """
    Save the final model with the same defensive logic used for checkpoints.
    """

    target = Path(save_path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        model.save(str(target))
        print(f"final_model_saved={target}.zip")
    except OSError as exc:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fallback = target.parent / f"{target.name}_{timestamp}"
        model.save(str(fallback))
        print(f"final_model_saved_fallback={fallback}.zip")
        print(f"final_model_original_path_failed={target} ({type(exc).__name__}: {exc})")


def parse_args():
    parser = argparse.ArgumentParser(description="Train the multi-agent PPO fleet scheduler.")
    parser.add_argument("--timesteps", type=int, default=300000, help="Total training timesteps.")
    parser.add_argument("--num-envs", type=int, default=4, help="Number of vectorized environments.")
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED, help="Base random seed.")
    parser.add_argument(
        "--save-path",
        type=str,
        default=os.path.join("models", "rl_marl_scheduler_v1"),
        help="Path prefix for the saved final model.",
    )
    parser.add_argument(
        "--resume",
        type=str,
        default="",
        help="Optional existing PPO zip file to continue training from.",
    )
    parser.add_argument(
        "--scale-mix",
        type=str,
        default="small_focus",
        choices=["balanced", "small_focus", "curriculum", "small_recovery"],
        help=(
            "Training scale mixture. small_recovery is the safer continuation "
            "choice when small-scale performance is weak but pure small_focus is unstable."
        ),
    )
    parser.add_argument(
        "--map-profile-mix",
        type=str,
        default="default",
        choices=["default", "robust", "unseen_focus"],
        help="Map profile mixture. Use robust/unseen_focus to train for unfamiliar map layouts.",
    )
    parser.add_argument(
        "--feature-extractor",
        type=str,
        default="fleet",
        choices=["fleet", "attention"],
        help="Feature extractor for new training runs. Existing resumed models keep their saved extractor.",
    )
    parser.add_argument(
        "--learning-rate",
        type=float,
        default=3e-4,
        help="Initial learning rate used by the linear decay schedule.",
    )
    parser.add_argument(
        "--lr-final-ratio",
        type=float,
        default=0.15,
        help="Final learning-rate ratio kept at the end of the schedule.",
    )
    parser.add_argument(
        "--checkpoint-freq",
        type=int,
        default=50000,
        help="How often to save intermediate checkpoints.",
    )
    parser.add_argument(
        "--checkpoint-prefix",
        type=str,
        default=os.path.join("models", "marl_checkpoint"),
        help="Path prefix used by periodic checkpoints.",
    )
    parser.add_argument(
        "--eval-episodes",
        type=int,
        default=3,
        help="Episodes per scale used in the final quick evaluation.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    device = check_device()
    env = build_env(
        num_envs=args.num_envs,
        base_seed=args.seed,
        scale_mix=args.scale_mix,
        map_profile_mix=args.map_profile_mix,
    )
    tensorboard_log = "logs_v4" if has_tensorboard() else None
    if tensorboard_log is None:
        print("tensorboard not found, training will continue without TensorBoard logging.")

    extractor_class = AttentionFleetFeatureExtractor if args.feature_extractor == "attention" else FleetFeatureExtractor
    policy_kwargs = dict(
        features_extractor_class=extractor_class,
        features_extractor_kwargs=dict(features_dim=256),
        net_arch=dict(pi=[256, 128], vf=[256, 128]),
        activation_fn=nn.ReLU,
    )

    if args.resume:
        print(f"Resuming from {args.resume}")
        model = PPO.load(args.resume, env=env, device=device)
        configure_loaded_model(
            model,
            learning_rate=args.learning_rate,
            lr_final_ratio=args.lr_final_ratio,
        )
    else:
        model = PPO(
            "MlpPolicy",
            env,
            device=device,
            learning_rate=linear_schedule(args.learning_rate, final_ratio=args.lr_final_ratio),
            n_steps=512,
            batch_size=512,
            n_epochs=8,
            gamma=0.995,
            gae_lambda=0.97,
            ent_coef=0.01,
            vf_coef=0.6,
            clip_range=0.2,
            normalize_advantage=True,
            tensorboard_log=tensorboard_log,
            policy_kwargs=policy_kwargs,
            verbose=1,
            seed=args.seed,
        )

    callbacks = CallbackList(
        [
            MetricsCallback(check_freq=2000),
            SaveEveryNStepsCallback(save_freq=args.checkpoint_freq, save_path=args.checkpoint_prefix),
        ]
    )

    start_time = time.time()
    model.learn(total_timesteps=args.timesteps, callback=callbacks, reset_num_timesteps=not bool(args.resume))
    elapsed = time.time() - start_time
    print(f"training_finished_seconds={elapsed:.2f}")

    save_final_model(model, args.save_path)

    summary = evaluate(model, episodes_per_scale=args.eval_episodes)
    print_evaluation(summary)


if __name__ == "__main__":
    main()

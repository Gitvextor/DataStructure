#train_rl3_v3
import torch
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.callbacks import BaseCallback
from rl_env3 import LogisticsEnv
import time
import os
import sys
from typing import Callable

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)
from path_utils import get_resource_path

try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False

def check_gpu():
    if torch.cuda.is_available():
        print(f"✅ 检测到 GPU: {torch.cuda.get_device_name(0)}")
        print("🚀 强化学习将使用显卡加速！")
        return "cuda"
    else:
        print("⚠️ 未检测到 GPU，将使用 CPU 训练（会慢很多）")
        return "cpu"

def linear_schedule(initial_value: float) -> Callable[[float], float]:
    def func(progress_remaining: float) -> float:
        return progress_remaining * initial_value
    return func

# ======================================================================
# 🌟 回调函数 (V3 版本标记)
# ======================================================================
class StopOnKeyCallback(BaseCallback):
    def __init__(self, stop_key='q', verbose=0):
        super().__init__(verbose)
        self.stop_key = stop_key

    def _on_step(self) -> bool:
        if HAS_KEYBOARD and keyboard.is_pressed(self.stop_key):
            print(f"\n\n🚨 [中断指令] 检测到按下 '{self.stop_key.upper()}' 键！")
            print("正在安全结算当前回合，准备保存并退出...")
            return False
        return True

class MetricsCallback(BaseCallback):
    def __init__(self, check_freq=1024, verbose=0):
        super().__init__(verbose)
        self.check_freq = check_freq
        self.episode_rewards = []
        self.episode_lengths = []

    def _on_step(self) -> bool:
        if self.locals.get('dones')[0]:
            if len(self.locals['infos']) > 0:
                info = self.locals['infos'][0]
                if 'episode' in info:
                    self.episode_rewards.append(info['episode']['r'])
                    self.episode_lengths.append(info['episode']['l'])

        if self.n_calls % self.check_freq == 0:
            print(f"\n{'='*60}")
            # ✅ V3 标记
            print(f"📊 [V3 训练监控] 本次新增步数: {self.n_calls} | 总步数: {self.num_timesteps}")

            if 'train/policy_loss' in self.logger.name_to_value:
                print(f"  🎯 Policy Loss: {self.logger.name_to_value['train/policy_loss']:.4f}")
            if 'train/value_loss' in self.logger.name_to_value:
                print(f"  💰 Value Loss: {self.logger.name_to_value['train/value_loss']:.4f}")
            if 'train/entropy_loss' in self.logger.name_to_value:
                print(f"  🎲 Entropy: {self.logger.name_to_value['train/entropy_loss']:.4f}")

            if 'train/explained_variance' in self.logger.name_to_value:
                ev = self.logger.name_to_value['train/explained_variance']
                print(f"  🔍 Explained Variance: {ev:.4f}", end="")
                if ev < 0:    print(" ⚠️ 负值！Value网络预测比均值还差")
                elif ev < 0.3: print(" ⚠️ 太低！模型还在瞎猜")
                elif ev > 0.7: print(" ✅ 良好！模型理解了价值函数")
                else:          print()

            if 'train/clip_fraction' in self.logger.name_to_value:
                cf = self.logger.name_to_value['train/clip_fraction']
                print(f"  ✂️ Clip Fraction: {cf:.4f}", end="")
                if cf > 0.3:   print(" ⚠️ 过高！策略更新太激进")
                elif cf < 0.05: print(" ⚠️ 过低！策略几乎不更新")
                else:           print(" ✅ 正常")

            if len(self.episode_rewards) > 0:
                recent = self.episode_rewards[-10:]
                print(f"  🏆 近10轮平均奖励: {np.mean(recent):.2f} (±{np.std(recent):.2f})")
                print(f"  📏 近10轮平均步长: {np.mean(self.episode_lengths[-10:]):.1f}")
            print(f"{'='*60}\n")
        return True

class SaveEveryNStepsCallback(BaseCallback):
    # ✅ V3 默认保存路径改为 v3
    def __init__(self, save_freq: int = 1024, save_path: str = "models/rl_checkpoint_v3", verbose=0):
        super().__init__(verbose)
        self.save_freq = save_freq
        self.save_path = save_path
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

    def _on_step(self) -> bool:
        if self.n_calls % self.save_freq == 0:
            step = self.num_timesteps
            filename = f"{self.save_path}_{step}.zip"
            self.model.save(filename)
            print(f"💾 自动保存 V3 检查点: {filename}")
        return True

def main():
    device = check_gpu()

    # 1. 日志目录 → logs_v3
    log_dir = "./logs_v3/"
    os.makedirs(log_dir, exist_ok=True)

    # 2. 实例化环境
    env = DummyVecEnv([lambda: LogisticsEnv()])

    # ======================================================================
    # 3. 🚀 V3 核心：加载 V2 模型继续训练
    # ======================================================================
    # ⚠️ 把下面路径改成你实际的 V2 模型路径
    model_path = get_resource_path(os.path.join("models", "rl_best_continuous_scheduler_v2.zip"), __file__)

    print(f"\n正在加载 V2 模型: {model_path}")

    custom_objects = {
        "learning_rate": linear_schedule(0.0003),   # 正经训练用标准PPO学习率
        "tensorboard_log": log_dir,
        "n_steps": 4096,                             # 样本量要大，环境复杂需要更多经验
        "batch_size": 256,                           # 配合4096的n_steps
        "n_epochs": 10,                              # 每批数据多训练几遍
        "vf_coef": 0.8,                              # Value网络权重拉高，当前explained_variance只有0.07
        "ent_coef": 0.02,                            # 探索性稍高，正经训练不能太快收敛
        "max_grad_norm": 0.5,                        # 梯度裁剪保持稳定
        "gamma": 0.99,                               # 长期回报折扣，物流场景时序长必须高
        "gae_lambda": 0.95,                          # GAE标准值
    }

    try:
        model = PPO.load(model_path, env=env, device=device, custom_objects=custom_objects)
        print("✅ V2 模型加载成功！准备开始 V3 阶段训练...")
        print(f"   当前模型总步数: {model.num_timesteps}")
    except Exception as e:
        print(f"❌ 模型加载失败，请检查路径或维度是否匹配: {e}")
        import traceback
        traceback.print_exc()
        exit()

    # 4. 开始 V3 训练
    print("\n" + "=" * 50)
    print("🚀 开始 V3 阶段训练！(目标: 再跑 30 万步，精细微调)")
    if HAS_KEYBOARD:
        print("⌨️  训练中随时长按键盘【Q】键，即可提前结束并保存！")
    print("=" * 50 + "\n")

    callbacks = [
        StopOnKeyCallback(stop_key='q'),
        MetricsCallback(check_freq=1024),
        SaveEveryNStepsCallback(save_freq=1024, save_path="models/rl_checkpoint_v3")
    ]

    start_time = time.time()
    try:
        model.learn(
            total_timesteps=300000,
            callback=callbacks,
            reset_num_timesteps=False,   # ✅ 步数接着 V2 累计，Tensorboard 曲线不断
            tb_log_name="PPO_v3"         # ✅ logs_v3 下单独建文件夹，方便和 V2 对比
        )
        print("\n✅ V3 训练完成！达到预设的总步数。")
    except KeyboardInterrupt:
        print("\n⚠️ 收到人工中断信号 (Ctrl+C)，提前结束训练！")

    end_time = time.time()
    print(f"\n⏱️ 训练结束！耗时: {end_time - start_time:.2f} 秒")

    # 5. 保存 V3 模型
    v3_save_path = get_resource_path(os.path.join("models", "rl_best_continuous_scheduler_v3"), __file__)
    model.save(v3_save_path)
    print(f"✅ V3 模型已保存到 {v3_save_path}.zip")

    # ====================================================================
    # 6. 演习推演
    # ====================================================================
    print("\n🎬 正在使用 V3 模型进入演习推演...")

    test_env = env.envs[0]
    obs, info = test_env.reset()

    action_history = []
    step_count = 0

    # 4 维动作空间（与 rl_env3 保持一致）
    strategy_counts = {
        "[优先拉近的]": 0,
        "[优先救急的]": 0,
        "[优先填空车的]": 0,
        "[优先高电量的]": 0,
    }
    strategy_keys = list(strategy_counts.keys())

    while True:
        action, _ = model.predict(obs, deterministic=True)
        action_history.append(action)

        dominant_index = int(np.argmax(action))
        if dominant_index < len(strategy_keys):
            strategy_counts[strategy_keys[dominant_index]] += 1

        obs, reward, done, truncated, info = test_env.step(action)
        step_count += 1

        if done or truncated:
            break

    completed_count = len(test_env.engine.completed_tasks)
    failed_count    = len(test_env.engine.failed_tasks)
    pending_count   = len([t for t in test_env.engine.all_tasks if t.status.name == "PENDING"])

    avg_weights = np.mean(action_history, axis=0) if action_history else [0, 0, 0, 0]

    print("\n" + "🌟" * 20)
    print(f"🎯 演习结束！推演步数: {step_count}")
    print("【📈 最终业务成绩单】")
    print(f"  📦 成功斩获: {completed_count} 单")
    print(f"  ❌ 违约烂单: {failed_count} 单")
    print(f"  ⏳ 最终压仓: {pending_count} 单")

    print("\n【🤖 AI 宏观博弈权重】")
    labels = ["📏 距离", "⏰ 时间", "🚚 载重", "🔋 电量"]
    for i, label in enumerate(labels):
        if i < len(avg_weights):
            print(f"  {label}权重: {avg_weights[i]:+.3f}")

    print("\n【🧠 动态主导策略雷达】")
    for k, v in strategy_counts.items():
        print(f"  {k}: {v} 次决断")
    print("🌟" * 20 + "\n")

if __name__ == "__main__":
    main()

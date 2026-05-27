import torch
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.callbacks import BaseCallback
from rl_env3 import LogisticsEnv
import time
import os
from typing import Callable

# 尝试导入键盘库 (用于 Q 键终止)
try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False

def check_gpu():
    if torch.cuda.is_available():
        print(f"✅ 检测到 GPU: {torch.cuda.get_device_name(0)}")
        return "cuda"
    else:
        print("⚠️ 未检测到 GPU，将使用 CPU 训练")
        return "cpu"

# 动态学习率：继续训练时，建议初始学习率比第一次训练低一点，防止破坏已学到的特征
def linear_schedule(initial_value: float) -> Callable[[float], float]:
    def func(progress_remaining: float) -> float:
        return progress_remaining * initial_value
    return func

# ======================================================================
# 回调函数 (与原版保持一致)
# ======================================================================
class StopOnKeyCallback(BaseCallback):
    def __init__(self, stop_key='q', verbose=0):
        super().__init__(verbose)
        self.stop_key = stop_key

    def _on_step(self) -> bool:
        if HAS_KEYBOARD and keyboard.is_pressed(self.stop_key):
            print(f"\n\n🚨 [中断指令] 检测到按下 '{self.stop_key.upper()}' 键！安全退出中...")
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
            # 注意：这里打印的是全局总步数 (包含之前训练的步数)
            print(f"📊 [续训监控] 当前全局步数: {self.num_timesteps}") 
            
            if 'policy_loss' in self.logger.name_to_value:
                print(f"  🎯 Policy Loss: {self.logger.name_to_value['train/policy_loss']:.4f}")
            if 'value_loss' in self.logger.name_to_value:
                print(f"  💰 Value Loss: {self.logger.name_to_value['train/value_loss']:.4f}")
            if 'explained_variance' in self.logger.name_to_value:
                ev = self.logger.name_to_value['train/explained_variance']
                print(f"  🔍 Explained Variance: {ev:.4f}")
            
            if len(self.episode_rewards) > 0:
                recent_rewards = self.episode_rewards[-10:]
                print(f"  🏆 近10轮平均奖励: {np.mean(recent_rewards):.2f} (±{np.std(recent_rewards):.2f})")
            print(f"{'='*60}\n")
        return True

class SaveEveryNStepsCallback(BaseCallback):
    def __init__(self, save_freq: int = 1024, save_path: str = "models/rl_checkpoint_continued", verbose=0):
        super().__init__(verbose)
        self.save_freq = save_freq
        self.save_path = save_path
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

    def _on_step(self) -> bool:
        if self.n_calls % self.save_freq == 0:
            step = self.num_timesteps # 使用全局步数命名
            filename = f"{self.save_path}_{step}.zip"
            self.model.save(filename)
            print(f"💾 自动保存续训模型: {filename}")
        return True

def main():
    device = check_gpu()
    log_dir = "./logs/"
    os.makedirs(log_dir, exist_ok=True)

    # 1. 实例化环境
    env = DummyVecEnv([lambda: LogisticsEnv(scale='medium')])

    # ======================================================================
    # 🌟 核心修改：加载已有模型，而不是新建模型
    # ======================================================================
    # 你可以修改这里的路径，比如加载某个特定的 checkpoint: "models/rl_checkpoint_150000.zip"
    MODEL_PATH = "models/rl_best_continuous_scheduler.zip" 
    
    if not os.path.exists(MODEL_PATH):
        print(f"❌ 找不到模型文件: {MODEL_PATH}")
        print("请检查路径是否正确！")
        return

    print(f"\n🔄 正在加载已有模型: {MODEL_PATH}")
    
    # 💡 技巧：继续训练时，我们通常会把学习率调低一点（微调 Fine-tuning）
    # 原来是 0.0003，现在我们用 0.0001 开始慢慢降
    custom_objects = {
        "learning_rate": linear_schedule(0.0001),
        "clip_range": 0.2, # 保持原有的 clip 约束
    }

    # 加载模型并绑定新环境
    model = PPO.load(
        MODEL_PATH, 
        env=env, 
        device=device,
        custom_objects=custom_objects, # 注入新的学习率
        tensorboard_log=log_dir        # 确保日志继续写入
    )
    
    print("✅ 模型加载成功！准备继续训练...")

    # 2. 设置回调
    callbacks = [
        StopOnKeyCallback(stop_key='q'), 
        MetricsCallback(check_freq=1024), 
        SaveEveryNStepsCallback(save_freq=1024)
    ]

    # 3. 开始续训
    print("\n" + "="*50)
    print("🚀 开始【断点续训】！")
    if HAS_KEYBOARD:
        print("⌨️  训练中随时长按键盘【Q】键，即可提前结束并保存！")
    print("="*50 + "\n")
    
    start_time = time.time()
    try:
        # ======================================================================
        # 🌟 核心修改：reset_num_timesteps=False
        # 这样 TensorBoard 的曲线会接着之前的步数继续画，而不是从 0 重新开始！
        # ======================================================================
        model.learn(
            total_timesteps=150000, # 计划再训练 15 万步
            callback=callbacks,
            reset_num_timesteps=False # ⚠️ 关键参数：不重置全局步数
        )
        print("\n✅ 续训完成！达到预设的总步数。")
    except KeyboardInterrupt:
        print("\n⚠️ 收到人工中断信号 (Ctrl+C)，提前结束训练！")
    end_time = time.time()

    print(f"\n⏱️ 续训耗时: {end_time - start_time:.2f} 秒")

    # 4. 保存续训后的最终模型 (覆盖原文件或另存为新文件)
    save_path = "models/rl_best_continuous_scheduler_v2"
    model.save(save_path)
    print(f"✅ 续训后的模型已保存到 {save_path}.zip")

    # ====================================================================
    # 5. 演习推演 (与原版一致)
    # ====================================================================
    print("\n🎬 正在进入演习推演...")
    test_env = env.envs[0] 
    obs, info = test_env.reset()
    step_count = 0
    
    while True:
        action, _ = model.predict(obs, deterministic=True)
        obs, reward, done, truncated, info = test_env.step(action)
        step_count += 1
        if done or truncated:
            break

    completed_count = len(test_env.engine.completed_tasks)
    failed_count = len(test_env.engine.failed_tasks)
    pending_count = len([t for t in test_env.engine.all_tasks if t.status.name == "PENDING"])
    
    print("\n" + "🌟" * 20)
    print(f"🎯 演习结束！本次仿真共经历推演步数: {step_count}")
    print("【📈 续训后最终业务成绩单】")
    print(f"  📦 成功斩获: {completed_count} 单")
    print(f"  ❌ 违约烂单: {failed_count} 单")
    print(f"  ⏳ 最终压仓: {pending_count} 单")
    print("🌟" * 20 + "\n")

if __name__ == "__main__":
    main()
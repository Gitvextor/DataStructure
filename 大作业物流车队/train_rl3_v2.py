import torch
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.callbacks import BaseCallback

# ⚠️ 注意：这里我用了 rl_env3，确保它输出的是和你模型匹配的维度 (比如 43维)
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

# 尝试导入键盘库 (用于 Q 键终止)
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

# 动态学习率：随训练进度从 initial_value 慢慢降到 0
def linear_schedule(initial_value: float) -> Callable[[float], float]:
    def func(progress_remaining: float) -> float:
        return progress_remaining * initial_value
    return func

# ======================================================================
# 🌟 回调函数保持不变
# ======================================================================
class StopOnKeyCallback(BaseCallback):
    def __init__(self, stop_key='q', verbose=0):
        super().__init__(verbose)
        self.stop_key = stop_key

    def _on_step(self) -> bool:
        if HAS_KEYBOARD and keyboard.is_pressed(self.stop_key):
            print(f"\n\n🚨 [中断指令] 检测到按下 '{self.stop_key.upper()}' 键！")
            print("正在安全结算当前回合，拔出经验池，准备保存并退出...")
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
            # 注意：因为是续训，这里的 n_calls 是本次续训的步数
            print(f"📊 [V2 训练监控] 本次新增步数: {self.n_calls} | 总步数: {self.num_timesteps}")
            
            if 'policy_loss' in self.logger.name_to_value:
                print(f"  🎯 Policy Loss: {self.logger.name_to_value['train/policy_loss']:.4f}")
            if 'value_loss' in self.logger.name_to_value:
                print(f"  💰 Value Loss: {self.logger.name_to_value['train/value_loss']:.4f}")
            if 'entropy_loss' in self.logger.name_to_value:
                print(f"  🎲 Entropy: {self.logger.name_to_value['train/entropy_loss']:.4f}")
            
            if 'explained_variance' in self.logger.name_to_value:
                ev = self.logger.name_to_value['train/explained_variance']
                print(f"  🔍 Explained Variance: {ev:.4f}", end="")
                if ev < 0: print(" ⚠️ 负值！")
                elif ev < 0.3: print(" ⚠️ 太低！")
                elif ev > 0.7: print(" ✅ 良好！")
                else: print()
            
            if len(self.episode_rewards) > 0:
                recent_rewards = self.episode_rewards[-10:]
                print(f"  🏆 近10轮平均奖励: {np.mean(recent_rewards):.2f} (±{np.std(recent_rewards):.2f})")
            print(f"{'='*60}\n")
        return True

class SaveEveryNStepsCallback(BaseCallback):
    def __init__(self, save_freq: int = 1024, save_path: str = "models/rl_checkpoint_v2", verbose=0):
        super().__init__(verbose)
        self.save_freq = save_freq
        self.save_path = save_path
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

    def _on_step(self) -> bool:
        if self.n_calls % self.save_freq == 0:
            # 保存带步数的模型（如 rl_checkpoint_v2_10240.zip）
            step = self.num_timesteps
            filename = f"{self.save_path}_{step}.zip"
            self.model.save(filename)
            print(f"💾 自动保存 V2 检查点: {filename}")
        return True

def main():
    device = check_gpu()
    
    # 1. 创建日志目录用于 Tensorboard (新建一个 v2 文件夹，方便对比)
    log_dir = "./logs_v2/"
    os.makedirs(log_dir, exist_ok=True)

    # 2. 实例化环境
    env = DummyVecEnv([lambda: LogisticsEnv()])

    # 3. 🚀 核心修改：加载已有模型，而不是新建！
    model_path = get_resource_path(os.path.join("models", "rl_best_continuous_scheduler.zip"), __file__)
    
    print(f"\n正在加载已有模型: {model_path}")
    
    # 注入新的学习率和日志路径 (微调阶段，学习率设为 0.0001 比较稳妥)
    custom_objects = {
        "learning_rate": linear_schedule(0.0001),
        "tensorboard_log": log_dir,
        "n_steps": 1024
    }
    
    try:
        # 加载模型，并把新环境 env 挂载上去
        model = PPO.load(model_path, env=env, device=device, custom_objects=custom_objects)
        print("✅ 模型加载成功！准备开始断点续训...")
    except Exception as e:
        print(f"❌ 模型加载失败，请检查路径或维度是否匹配: {e}")
        exit()

    # 4. 开始训练
    print("\n" + "="*50)
    print("🚀 开始 V2 阶段训练！(目标: 再跑 30 万步)")
    if HAS_KEYBOARD:
        print("⌨️  训练中随时长按键盘【Q】键，即可提前结束并保存！")
    print("="*50 + "\n")
    
    callbacks = [
        StopOnKeyCallback(stop_key='q'), 
        MetricsCallback(check_freq=1024), 
        SaveEveryNStepsCallback(save_freq=1024, save_path="models/rl_checkpoint_v2")
    ]

    start_time = time.time()
    try:
        # 🚀 核心修改：再跑 300,000 步
        # reset_num_timesteps=False 表示步数接着之前的算，Tensorboard 曲线不会断！
        model.learn(total_timesteps=300000, callback=callbacks, reset_num_timesteps=False)
        print("\n✅ V2 训练完成！达到预设的总步数。")
    except KeyboardInterrupt:
        print("\n⚠️ 收到人工中断信号 (Ctrl+C)，提前结束训练！")
    end_time = time.time()

    print(f"\n⏱️ 训练结束！耗时: {end_time - start_time:.2f} 秒")

    # 5. 🚀 核心修改：保存为 V2 模型
    v2_save_path = get_resource_path(os.path.join("models", "rl_best_continuous_scheduler_v2"), __file__)
    model.save(v2_save_path)
    print(f"✅ V2 模型已保存到 {v2_save_path}.zip")

    # ====================================================================
    # 6. 测试与展示段落
    # ====================================================================
    print("\n🎬 正在使用 V2 模型进入演习推演...")
    
    test_env = env.envs[0] 
    obs, info = test_env.reset()
    
    action_history = [] 
    step_count = 0
    
    # 适配 5 维动作空间
    strategy_counts = {
        "[优先拉近的]": 0, 
        "[优先救急的]": 0, 
        "[优先填空车的]": 0, 
        "[优先高电量的]": 0,
        "[优先去充电的]": 0  # 新增第5维
    }
    strategy_keys = list(strategy_counts.keys())
    
    while True:
        action, _ = model.predict(obs, deterministic=True)
        action_history.append(action)
        
        dominant_index = int(np.argmax(action))
        # 防止越界保护
        if dominant_index < len(strategy_keys):
            strategy_counts[strategy_keys[dominant_index]] += 1
        
        obs, reward, done, truncated, info = test_env.step(action)
        step_count += 1
        
        if done or truncated:
            break

    completed_count = len(test_env.engine.completed_tasks)
    failed_count = len(test_env.engine.failed_tasks)
    pending_tasks = [t for t in test_env.engine.all_tasks if t.status.name == "PENDING"]
    pending_count = len(pending_tasks)
    
    avg_weights = np.mean(action_history, axis=0) if len(action_history)>0 else [0,0,0,0,0]
    
    print("\n" + "🌟" * 20)
    print(f"🎯 演习结束！本次仿真共经历推演步数: {step_count}")
    print("【📈 最终业务成绩单】")
    print(f"  📦 成功斩获: {completed_count} 单")
    print(f"  ❌ 违约烂单: {failed_count} 单")
    print(f"  ⏳ 最终压仓: {pending_count} 单")
    
    print("\n【🤖 AI 宏观博弈权重 (权值大小跨度 -1.0 ~ 1.0)】")
    print(f"  📏 距离权重: {avg_weights[0]:+.3f} ")
    print(f"  ⏰ 时间权重: {avg_weights[1]:+.3f} ")
    print(f"  🚚 载重权重: {avg_weights[2]:+.3f} ")
    print(f"  🔋 电量权重: {avg_weights[3]:+.3f} ")
    if len(avg_weights) > 4:
        print(f"  🔌 充电权重: {avg_weights[4]:+.3f} ")

    print("\n【🧠 动态主导策略雷达 (各逻辑作为“绝对首选”的次数)】")
    for k, v in strategy_counts.items():
        print(f"  {k}: {v} 次决断")
    print("🌟" * 20 + "\n")

if __name__ == "__main__":
    main()

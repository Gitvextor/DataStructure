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
# 🌟 新增：高级回调函数 (随时按 Q 键安全停止)
# ======================================================================
class StopOnKeyCallback(BaseCallback):
    def __init__(self, stop_key='q', verbose=0):
        super().__init__(verbose)
        self.stop_key = stop_key

    def _on_step(self) -> bool:
        if HAS_KEYBOARD and keyboard.is_pressed(self.stop_key):
            print(f"\n\n🚨 [中断指令] 检测到按下 '{self.stop_key.upper()}' 键！")
            print("正在安全结算当前回合，拔出经验池，准备保存并退出...")
            return False  # 返回 False 会让模型优雅地停止训练
        return True

# 在 StopOnKeyCallback 后面加这个类
class MetricsCallback(BaseCallback):
    # ==================== 【修改点 A 开始】 ====================
    # 原因：将默认的检查频率从 2048 改为 1024，以便更频繁地输出监控面板。
    def __init__(self, check_freq=1024, verbose=0):
    # ==================== 【修改点 A 结束】 ====================
        super().__init__(verbose)
        self.check_freq = check_freq
        self.episode_rewards = []
        self.episode_lengths = []
        
    def _on_step(self) -> bool:
        # 收集每个 episode 的奖励
        if self.locals.get('dones')[0]:
            if len(self.locals['infos']) > 0:
                info = self.locals['infos'][0]
                if 'episode' in info:
                    self.episode_rewards.append(info['episode']['r'])
                    self.episode_lengths.append(info['episode']['l'])
        
        # 每 check_freq 步打印一次
        if self.n_calls % self.check_freq == 0:
            print(f"\n{'='*60}")
            print(f"📊 [训练监控] 步数: {self.n_calls}")
            
            # 1. 策略网络指标
            if 'policy_loss' in self.logger.name_to_value:
                print(f"  🎯 Policy Loss: {self.logger.name_to_value['train/policy_loss']:.4f}")
            if 'value_loss' in self.logger.name_to_value:
                print(f"  💰 Value Loss: {self.logger.name_to_value['train/value_loss']:.4f}")
            if 'entropy_loss' in self.logger.name_to_value:
                print(f"  🎲 Entropy: {self.logger.name_to_value['train/entropy_loss']:.4f}")
            
            # 2. 学习率
            if 'learning_rate' in self.logger.name_to_value:
                print(f"  📉 Learning Rate: {self.logger.name_to_value['train/learning_rate']:.6f}")
            
            # 3. 关键诊断指标
            if 'explained_variance' in self.logger.name_to_value:
                ev = self.logger.name_to_value['train/explained_variance']
                print(f"  🔍 Explained Variance: {ev:.4f}", end="")
                if ev < 0:
                    print(" ⚠️ 负值！Value 网络预测比均值还差")
                elif ev < 0.3:
                    print(" ⚠️ 太低！模型还在瞎猜")
                elif ev > 0.7:
                    print(" ✅ 良好！模型理解了价值函数")
                else:
                    print()
            
            if 'clip_fraction' in self.logger.name_to_value:
                cf = self.logger.name_to_value['train/clip_fraction']
                print(f"  ✂️ Clip Fraction: {cf:.4f}", end="")
                if cf > 0.3:
                    print(" ⚠️ 过高！策略更新太激进")
                elif cf < 0.05:
                    print(" ⚠️ 过低！策略几乎不更新")
                else:
                    print(" ✅ 正常")
            
            # 4. Episode 统计
            if len(self.episode_rewards) > 0:
                recent_rewards = self.episode_rewards[-10:]
                print(f"  🏆 近10轮平均奖励: {np.mean(recent_rewards):.2f} (±{np.std(recent_rewards):.2f})")
                print(f"  📏 近10轮平均步长: {np.mean(self.episode_lengths[-10:]):.1f}")
            
            print(f"{'='*60}\n")
        
        return True

class SaveEveryNStepsCallback(BaseCallback):
    def __init__(self, save_freq: int = 1024, save_path: str = "models/rl_checkpoint", verbose=0):
        super().__init__(verbose)
        self.save_freq = save_freq
        self.save_path = save_path
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

    def _on_step(self) -> bool:
        if self.n_calls % self.save_freq == 0:
            # 保存带步数的模型（如 rl_checkpoint_10240.zip）
            step = self.n_calls
            filename = f"{self.save_path}_{step}.zip"
            self.model.save(filename)
            print(f"💾 自动保存模型: {filename} (步数: {step})")
        return True

def main():
    device = check_gpu()
    
    # 1. 创建日志目录用于 Tensorboard
    log_dir = "./logs/"
    os.makedirs(log_dir, exist_ok=True)

    # 2. 实例化环境 (DummyVecEnv 是给模型训练用的外壳)
    env = DummyVecEnv([lambda: LogisticsEnv(scale='medium')])
   
    import json
    os.makedirs("models", exist_ok=True)
    _inner_env = env.envs[0]
    _inner_env.engine.graph.save_to_json("models/map_config.json")

    # 3. 创建 PPO 模型 (连续动作超大杯)
    print("\n正在初始化 PPO 连续动作预判模型...")
        
    # 定义更深、更宽的神经网络 (扩容 AI 大脑)
    policy_kwargs = dict(net_arch=dict(pi=[256, 256], vf=[256, 256]))
    
    model = PPO(
        "MlpPolicy", 
        env, 
        verbose=1,     
        device=device, 
        policy_kwargs=policy_kwargs,            
        learning_rate=linear_schedule(0.0003),  # 动态学习率
        # ==================== 【修改点 B 开始】 ====================
        # 原因：SB3 只有在走完 n_steps 后才会计算 Loss 和更新网络。
        # 为了让每 1024 步打印时能看到最新的 Loss，必须把 n_steps 也降到 1024。
        n_steps=1024,  
        # ==================== 【修改点 B 结束】 ====================
        batch_size=128, 
        ent_coef=0.01,   # 连续空间探索系数不宜太大，0.01 恰到好处
        gamma=0.99,      # 加上远见系数，保证它看重未来奖励
                
        # ==================== 修改点 B 开始：显式声明 GAE lambda ====================
        # 【原代码】：无此参数（依赖默认值 0.95）
        # 【修改原因】：
        # SB3 默认 gae_lambda=0.95，本来是对的。
        # 但必须显式写出，原因有二：
        # 1. 防止队友或未来的你"以为没设置"而手动改成 1.0（退化为 MC，高方差）
        # 2. 显式声明是工程规范，让代码自文档化
        gae_lambda=0.95,   # GAE λ=0.95：平衡偏差与方差的黄金值
        # ==================== 修改点 B 结束 ====================
              # ==================== 修改点 C 开始：开启 value loss clipping ====================
        # 【原代码】：无此参数（默认 None，即不做 value clipping）
        # 【修改原因】：
        # 这是导致 value_loss=1.02e+5 的核心原因！
        # 当 clip_range_vf=None 时，价值网络的每次更新没有上界约束，
        # 一个离群的 reward（如 new_failed_count*15.0 = -75分）会让 value 网络
        # 单步跳跃极大，引发梯度爆炸，导致 explained_variance 永远≈0。
        # 设为与 clip_range 相同的 0.2，即开启 value clipping（等价于前面说的 torch 手写版）。
        clip_range_vf=0.2,   # ⚠️ 关键！开启 value loss clipping，防止 critic 崩溃
        # ==================== 修改点 C 结束 ====================
        
        # ==================== 修改点 D 开始：降低 value loss 权重 + 减少重复训练 ====================
        # 【原代码】：无此参数（vf_coef 默认 0.5，n_epochs 默认 10）
        # 【修改原因】：
        # vf_coef=0.5 + LR=0.5（原值）= value 网络更新幅度极大，policy 被 value 噪声淹没。
        # 现在 LR 已降到 3e-4，但 vf_coef 也应适当降低，给 policy network 更大的相对权重。
        # n_epochs=5（而非默认 10）：减少每批数据的重复利用，防止在早期稀疏奖励下过拟合。
        vf_coef=0.3,    # 降低 value loss 权重（原默认 0.5），防止 critic 主导梯度方向
        n_epochs=5,     # 每批 rollout 数据只训练 5 遍（原默认 10），防止早期过拟合
        # ==================== 修改点 D 结束 ====================
        
        tensorboard_log=log_dir
    )

    # 4. 开始训练
    print("\n" + "="*50)
    print("🚀 开始训练！(连续权重架构)")
    if HAS_KEYBOARD:
        print("⌨️  训练中随时长按键盘【Q】键，即可提前结束并保存！")
    else:
        print("⌨️  (未检测到 keyboard 库，按 Ctrl+C 随时停止并保存)")
    print("="*50 + "\n")
    
    # 初始化按键停止的回调
    key_callback = StopOnKeyCallback(stop_key='q')

    # ==================== 【修改点 C 开始】 ====================
    # 原因：实例化时同步修改为 1024 步，与 n_steps 保持一致。
    metrics_callback = MetricsCallback(check_freq=1024)  # 每1024步打印一次
    # ==================== 【修改点 C 结束】 ====================
    
    start_time = time.time()
    # 替换原来的 callback 列表：
    callbacks = [key_callback, metrics_callback, SaveEveryNStepsCallback(save_freq=1024)]

    try:
        # 训练 15万 ~ 30万 步
        # 替换原来的 callback 列表：

        model.learn(total_timesteps=150000, callback=callbacks)
        print("\n✅ 训练完成！达到预设的总步数。")
    except KeyboardInterrupt:
        print("\n⚠️ 收到人工中断信号 (Ctrl+C)，提前结束训练！")
    end_time = time.time()

    print(f"\n⏱️ 训练结束！耗时: {end_time - start_time:.2f} 秒")

    # 5. 保存模型
    model.save("models/rl_best_continuous_scheduler")
    print("✅ 模型已保存到 models/rl_best_continuous_scheduler.zip")

    # ====================================================================
    # 6. 干净清爽的测试与展示段落 (重构为连续分析模式)
    # ====================================================================
    print("\n🎬 正在加载最佳模型，进入演习推演...")
    
    test_env = env.envs[0] 
    obs, info = test_env.reset()
    
    action_history = [] 
    step_count = 0
    
    # 用于统计 AI 每一步最依赖哪个策略倾向
    strategy_counts = {"[优先拉近的]": 0, "[优先救急的]": 0, "[优先填空车的]": 0, "[优先高电量的]": 0}
    strategy_keys = list(strategy_counts.keys())
    
    while True:
        # PPO 输出一组分布连续预测 [-0.8, 0.5, 0.2, 0.9]
        action, _ = model.predict(obs, deterministic=True)
        action_history.append(action)
        
        # 找出当前步骤中，AI 给出的最高权重是哪一个 (即当前绝对主导逻辑)
        dominant_index = int(np.argmax(action))
        strategy_counts[strategy_keys[dominant_index]] += 1
        
        # 推进底层环境
        obs, reward, done, truncated, info = test_env.step(action)
        step_count += 1
        
        if done or truncated:
            break

    # === 展示真正的业务数据 ===
    completed_count = len(test_env.engine.completed_tasks)
    failed_count = len(test_env.engine.failed_tasks)
    pending_tasks = [t for t in test_env.engine.all_tasks if t.status.name == "PENDING"]
    pending_count = len(pending_tasks)
    
    # 算出全局平均分偏好
    avg_weights = np.mean(action_history, axis=0) if len(action_history)>0 else [0,0,0,0]
    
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

    print("\n【🧠 动态主导策略雷达 (各逻辑作为“绝对首选”的次数)】")
    for k, v in strategy_counts.items():
        print(f"  {k}: {v} 次决断")
    print("🌟" * 20 + "\n")

if __name__ == "__main__":
    main()

import torch
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_env import LogisticsEnv
import time
import os

def check_gpu():
    if torch.cuda.is_available():
        print(f"✅ 检测到 GPU: {torch.cuda.get_device_name(0)}")
        print("🚀 强化学习将使用显卡加速！")
        return "cuda"
    else:
        print("⚠️ 未检测到 GPU，将使用 CPU 训练（会慢很多）")
        return "cpu"

def main():
    device = check_gpu()
    
    # 1. 创建日志目录
    log_dir = "./logs/"
    os.makedirs(log_dir, exist_ok=True)

    # 2. 实例化环境
    env = DummyVecEnv([lambda: LogisticsEnv()])

    # 3. 创建 PPO 模型 (Meta-Heuristic Agent)
    print("正在初始化 PPO 模型...")
    model = PPO(
        "MlpPolicy",   # 使用多层感知机网络
        env, 
        verbose=1,     # 打印详细进度
        device=device, # 强制使用 GPU
        learning_rate=0.0003,
        n_steps=2048,  # 每隔多少步升级一次大脑
        batch_size=64, # 显存够大，这个数字很安全
        tensorboard_log=log_dir
    )

    # 4. 开始训练
    print("\n" + "="*50)
    print("开始训练！按 Ctrl+C 可以随时停止。")
    print("观察 'ep_rew_mean' (平均奖励)，如果它在变大，说明 AI 变强了。")
    print("="*50 + "\n")
    
    start_time = time.time()
    # 训练 10万 步（对于你这个任务复杂度，10万步应该能看到明显效果）
    model.learn(total_timesteps=100000)
    end_time = time.time()

    print(f"\n训练结束！耗时: {end_time - start_time:.2f} 秒")

    # 5. 保存模型
    model.save("models/rl_best_scheduler")
    print("模型已保存到 models/rl_best_scheduler.zip")

    # 6. 简单的测试与展示
    print("\n正在演示 AI 的操作...")
    obs = env.reset()
    total_reward = 0.0 # <--- 加上 .0，保证它是浮点数类型
    actions_count = {0:0, 1:0, 2:0, 3:0}
    
    for i in range(1000):
        # predict 会返回 AI 认为最好的动作
        action, _ = model.predict(obs, deterministic=True)
        
        # ================= 修复点 1: 安全提取 Action =================
        action_scalar = int(action.item() if hasattr(action, 'item') else action)
        actions_count[action_scalar] += 1
        
        obs, reward, done, _ = env.step(action)
        
        # ================= 修复点 2: 安全提取 Reward =================
        reward_scalar = float(reward.item() if hasattr(reward, 'item') else reward)
        total_reward += reward_scalar
        
        # ================= 修复点 3: 安全提取 Done =================
        done_scalar = bool(done.item() if hasattr(done, 'item') else done)
        if done_scalar:
            break
            
    print(f"演示结束。AI 总得分: {total_reward:.2f}")
    print(f"AI 策略分布: {actions_count}")
    print("(0:等待, 1:最近优先, 2:最大载重, 3:后悔值)")

if __name__ == "__main__":
    main()
"""
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_env import LogisticsEnv
import time
import os

def check_gpu():
    if torch.cuda.is_available():
        print(f"✅ 检测到 GPU: {torch.cuda.get_device_name(0)}")
        print("🚀 强化学习将使用显卡加速！")
        return "cuda"
    else:
        print("⚠️ 未检测到 GPU，将使用 CPU 训练（会慢很多）")
        return "cpu"

def main():
    device = check_gpu()
    
    # 1. 创建日志目录
    log_dir = "./logs/"
    os.makedirs(log_dir, exist_ok=True)

    # 2. 实例化环境
    env = DummyVecEnv([lambda: LogisticsEnv()])

    # 3. 创建 PPO 模型 (Meta-Heuristic Agent)
    print("正在初始化 PPO 模型...")
    model = PPO(
        "MlpPolicy",   # 使用多层感知机网络
        env, 
        verbose=1,     # 打印详细进度
        device=device, # 强制使用 GPU
        learning_rate=0.0003,
        n_steps=2048,  # 每隔多少步升级一次大脑
        batch_size=64, # 显存够大，这个数字很安全
        tensorboard_log=log_dir
    )

    # 4. 开始训练
    print("\n" + "="*50)
    print("开始训练！按 Ctrl+C 可以随时停止。")
    print("观察 'ep_rew_mean' (平均奖励)，如果它在变大，说明 AI 变强了。")
    print("="*50 + "\n")
    
    start_time = time.time()
    # 训练 10万 步（对于你这个任务复杂度，10万步应该能看到明显效果）
    model.learn(total_timesteps=100000)
    end_time = time.time()

    print(f"\n训练结束！耗时: {end_time - start_time:.2f} 秒")

    # 5. 保存模型
    model.save("models/rl_best_scheduler")
    print("模型已保存到 models/rl_best_scheduler.zip")

    # 6. 简单的测试与展示
    print("\n正在演示 AI 的操作...")
    obs = env.reset()
    total_reward = 0
    actions_count = {0:0, 1:0, 2:0, 3:0}
    
    for i in range(1000):
        # predict 会返回 AI 认为最好的动作
        action, _ = model.predict(obs, deterministic=True)
        actions_count[int(action)] += 1
        
        obs, reward, done, _ = env.step(action)
        total_reward += reward
        if done:
            break
            
    print(f"演示结束。AI 总得分: {total_reward:.2f}")
    print(f"AI 策略分布: {actions_count}")
    print("(0:等待, 1:最近优先, 2:最大载重, 3:后悔值)")

if __name__ == "__main__":
    main()
    """
import os
import sys
import numpy as np
import torch
from stable_baselines3 import PPO

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)
from path_utils import get_resource_path

# 确保这里的 LogisticsEnv 是你真实存在环境的类名
from rl_env3 import LogisticsEnv 

print("🚀 正在加载环境和模型，准备进行 43 维度最终大考...")

# 1. 实例化你的环境
env = LogisticsEnv()

# 2. 加载模型 (⚠️注意：这个 zip 文件必须是你用 43 维环境重新训练出来的新模型！)
model_path = get_resource_path(os.path.join("models", "rl_best_continuous_scheduler.zip"), __file__)
try:
    model = PPO.load(model_path)
    print(f"✅ 模型加载成功！模型期望的观测维度是: {model.observation_space.shape}")
except Exception as e:
    print(f"❌ 加载失败，请检查路径中是否有这个 zip 文件: {e}")
    exit()

# 3. 开始测试运行
obs, info = env.reset()
done = False

# 记录跑了多少步，方便观察
steps = 0 

while not done:
    # ==================== 🚀 43 维度保护机制 ====================
    # 如果你的环境因为某些原因输出了 44 维，这里强制截断到 43 维
    # 确保包含：40维(车辆) + 2维(任务) + 1维(电价) = 43维
    if obs.shape[0] > 43:
        obs = obs[:43]
    elif obs.shape[0] < 43:
        raise ValueError(f"❌ 严重错误：环境输出的维度只有 {obs.shape[0]}，不足 43 维！")
    # ===========================================================

    # deterministic=True 是真正的实战状态，不带任何探索和瞎摸，只用学到的最好策略
    action, _states = model.predict(obs, deterministic=True)
    
    # 获取环境反馈
    obs, reward, terminated, truncated, info = env.step(action)
    
    # 在新的 Gym 接口中，terminated(完成)或truncated(超时/到达最大步数) 都代表一局结束
    done = terminated or truncated
    
    steps += 1
    if steps % 500 == 0:
        print(f"  正在推演中... 已执行仿真步数: {steps}")

print("🏁 仿真大考结束！")

# 4. 统计成绩
# 找到状态是 COMPLETED 的任务数量
completed_tasks = [t for t in env.engine.all_tasks if t.status.name == "COMPLETED"]
total_tasks_count = len(env.engine.all_tasks)
completed_count = len(completed_tasks)

# 计算并打印
completion_rate = (completed_count / total_tasks_count) * 100 if total_tasks_count > 0 else 0

print("-" * 40)
print(f"总任务数: {total_tasks_count}")
print(f"AI 成功完成任务数: {completed_count}")
print(f"🎯 AI 的最终派单完成率: {completion_rate:.2f} %")
print("-" * 40)

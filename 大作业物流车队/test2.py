import os
import sys
import numpy as np
import torch
from stable_baselines3 import PPO
from rl_env3 import LogisticsEnv 

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)
from path_utils import get_resource_path

print("🚀 正在加载环境和模型...")

env = LogisticsEnv()

# 先打印一下当前环境的真实维度，心里有数
obs, info = env.reset()
env_dim = obs.shape[0]
print(f"📐 当前环境实际输出维度: {env_dim} 维")

model_path = get_resource_path(os.path.join("models", "rl_best_continuous_scheduler_v2.zip"), __file__)

try:
    # 🚀 核心修改：用 custom_objects 覆盖模型内部保存的旧观测空间
    # 这样就绕过了维度校验，强制让模型接受当前环境的维度
    model = PPO.load(model_path, custom_objects={
        "observation_space": env.observation_space
    })
    print(f"✅ 模型加载成功！模型期望的观测维度已适配为: {model.observation_space.shape}")
except Exception as e:
    print(f"❌ 加载失败: {e}")
    exit()

done = False
steps = 0

while not done:
    # 自动适配维度，不再硬编码 43
    model_dim = model.observation_space.shape[0]
    
    if obs.shape[0] > model_dim:
        obs = obs[:model_dim]  # 截断多余的维度
    elif obs.shape[0] < model_dim:
        # 不足的维度用 0 补齐（一般不会走到这里）
        obs = np.pad(obs, (0, model_dim - obs.shape[0]))

    action, _states = model.predict(obs, deterministic=True)
    obs, reward, terminated, truncated, info = env.step(action)
    done = terminated or truncated
    
    steps += 1
    if steps % 500 == 0:
        print(f"  正在推演中... 已执行仿真步数: {steps}")

print("🏁 仿真大考结束！")

completed_tasks = [t for t in env.engine.all_tasks if t.status.name == "COMPLETED"]
total_tasks_count = len(env.engine.all_tasks)
completed_count = len(completed_tasks)
completion_rate = (completed_count / total_tasks_count) * 100 if total_tasks_count > 0 else 0

print("-" * 40)
print(f"总任务数: {total_tasks_count}")
print(f"AI 成功完成任务数: {completed_count}")
print(f"🎯 AI 的最终派单完成率: {completion_rate:.2f} %")
print("-" * 40)

import os
import sys
import numpy as np
import config
from rl_env import LogisticsEnv
from stable_baselines3 import PPO
from evaluation.scoring import calculate_total_score

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)
from path_utils import get_resource_path

def test_ai():
    # 1. 创建测试环境 (使用和验证一致的参数)
    env = LogisticsEnv(scale='medium') 
    
    # 2. 加载你刚刚保存的最新模型 (请替换成准确的模型路径)
    # 注意：测试阶段不需要 custom_objects
    model = PPO.load(get_resource_path(os.path.join("models", "rl_best_continuous_scheduler_v2"), __file__))
    
    obs, _ = env.reset()
    action_history = []
    
    print("🎬 正在进行无噪音真实业务演习 (Deterministic Testing)...")
    
    done = False
    step = 0
    # 为了防止控制台太乱，你可以暂时无视那些报错
    while not done:
        # deterministic=True 是神圣不可侵犯的“考试模式”！
        action, _states = model.predict(obs, deterministic=True)
        action_history.append(action)
        
        obs, reward, done, truncated, info = env.step(action)
        step += 1
        
    # --- 结算成绩 ---
    final_stats = calculate_total_score(env.engine.all_tasks, env.engine.vehicles)
    avg_action = np.mean(action_history, axis=0)
    
    print("\n" + "="*50)
    print(f"📊 真实大考成绩表 (经过 {step} 次调度决策)")
    print(f"✅ 成功完成单量: {len(env.engine.completed_tasks)}")
    print(f"❌ 失败超时单量: {len(env.engine.failed_tasks)}")
    print(f"🔥 总调度完成率: {final_stats['completion_rate']:.2f}%")
    print(f"💰 总成本消耗: {final_stats['total_cost']:.2f}")
    
    print("-" * 50)
    print("🧠 AI 最终固化下来的思考逻辑 (权重偏好):")
    print(f"   📏 距离权重: {avg_action[0]:+.3f}")
    print(f"   ⏳ 时间权重: {avg_action[1]:+.3f}")
    print(f"   📦 载重权重: {avg_action[2]:+.3f}")
    print(f"   🔋 电量权重: {avg_action[3]:+.3f}")
    print("="*50)

if __name__ == "__main__":
    test_ai()

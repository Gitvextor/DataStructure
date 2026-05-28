import os
import sys
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from rl_env import LogisticsEnv  # ✅ 关键：与你的 train_rl.py 同目录

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)
from path_utils import get_resource_path

def main():
    # ===== 1. 重新构建与训练时一模一样的环境 =====
    # 注意：必须和 train_rl.py 中 `DummyVecEnv([lambda: LogisticsEnv()])` 完全一致
    env = DummyVecEnv([lambda: LogisticsEnv()])

    # ===== 2. 定义你要覆盖的新超参数（强心针）=====
    # 核心逻辑：用 lambda 创建一个“恒定学习率”，彻底覆盖原模型 decay 掉的学习率
    custom_objects = {
        "learning_rate": 3e-4,             # 拉回到初始值
        "lr_schedule": lambda _: 3e-4,     # 强制永不衰减
        "ent_coef": 0.001,                 # 非常小的熵系数 → 收敛更稳
        "clip_range": 0.2,                 # 保持不变
        "gamma": 0.99                      # 保持不变
    }

    # ===== 3. 加载你已训练好的模型（比如你保存的 models/rl_best_continuous_scheduler.zip）=====
    model_path = get_resource_path(os.path.join("models", "rl_best_continuous_scheduler.zip"), __file__)
    print(f"[INFO] 正在加载模型：{model_path}")
    
    model = PPO.load(
        model_path,
        env=env,
        custom_objects=custom_objects,
        device="cuda" if os.getenv("CUDA_VISIBLE_DEVICES") else "cpu"
    )
    print("[✅] 模型加载成功！学习率已强制重置为 0.0003")

    # ===== 4. 继续训练15万步（注意：reset_num_timesteps=False 是关键！）=====
    print("\n🚀 开始追加训练...")
    model.learn(
        total_timesteps=150000,
        reset_num_timesteps=False,      # 🔑 确保时间轴连续（TensorBoard横坐标接上15万）
        tb_log_name="PPO_resume",       # TensorBoard 新日志文件夹
        progress_bar=True               # 可选：加进度条（SB3 v2.2+支持）
    )

    # ===== 5. 保存新模型（命名体现版本）=====
    new_model_path = "models/rl_best_continuous_scheduler_v2_1_300k"
    model.save(new_model_path)
    print(f"\n🎉 训练完成！新模型已保存至：{new_model_path}.zip")

    # ===== 6. （可选）快速做一次验证，看是否真有提升 =====
    print("\n🧪 验证：跑一次 deterministic 演示...")
    test_env = env.envs[0]
    obs, _ = test_env.reset()
    action_hist = []
    step = 0
    while True:
        action, _ = model.predict(obs, deterministic=True)
        action_hist.append(action)
        obs, _, done, truncated, _ = test_env.step(action)
        step += 1
        if done or truncated:
            break

    from evaluation.scoring import calculate_total_score
    stats = calculate_total_score(test_env.engine.all_tasks, test_env.engine.vehicles)
    # 或者直接：
    from evaluation.scoring import calculate_total_score
    final_stats = calculate_total_score(test_env.engine.all_tasks, test_env.engine.vehicles)
    
    avg_w = np.mean(action_hist, axis=0)
    print(f"📊 演示结束 | 步数: {step} | 成功率: {final_stats['completion_rate']:.1f}%")
    print(f"🤖 平均权重: [dist:{avg_w[0]:+.3f}, time:{avg_w[1]:+.3f}, load:{avg_w[2]:+.3f}, batt:{avg_w[3]:+.3f}]")

if __name__ == "__main__":
    main()

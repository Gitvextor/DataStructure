# 在你的项目根目录，新建一个 smoke_test.py，粘贴运行：
from rl_env3 import LogisticsEnv
import numpy as np

print("🔥 冒烟测试开始...")
env = LogisticsEnv(scale='medium')
obs, info = env.reset()

print(f"✅ reset() 成功, obs.shape = {obs.shape}")
# ==================== 诊断代码（修复版） ====================
g = env.engine.graph  # CityGraph 对象

# ✅ 修复1：用 g.graph.nodes 访问 networkx 内部图
print(f"🔍 Graph info: nodes={len(g.graph.nodes)}, edges={len(g.graph.edges)}")

# ✅ 修复2：诊断从 depot(0) 到任务点的可达性
reachable = 0
unreachable = 0
for t in env.engine.all_tasks:
    d = g.get_distance(0, t.location_node)
    if d < float('inf'):
        reachable += 1
    else:
        unreachable += 1

print(f"🔍 Depot(0) 可达任务点: {reachable} / {reachable + unreachable}")
print(f"🔍 不可达(inf)任务点:   {unreachable} / {reachable + unreachable}")
print(f"🔍 充电站节点列表: {g.station_ids}")

# 抽查一个任务点的距离
if env.engine.all_tasks:
    t0 = env.engine.all_tasks[0]
    d = g.get_distance(0, t0.location_node)
    print(f"🔍 抽查: depot→task[{t0.location_node}] 距离={d:.2f}")
# ==================== 诊断结束 ====================
total_reward = 0
for step in range(400):
    action = np.array([0.5, 0.3, 0.2, 0.1, 0.0], dtype=np.float32)  # ← 5维！第5个是 charge_ratio_raw  # 固定动作测试
    obs, reward, done, truncated, info = env.step(action)
    total_reward += reward
    print(f"  Step {step+1}: reward={reward:.3f}, done={done}")
    if done:
        break

print(f"\n✅ 冒烟测试通过！累计奖励 = {total_reward:.3f}")
print("🚀 可以开始正式训练了！")
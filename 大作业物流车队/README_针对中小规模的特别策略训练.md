# 针对中小规模的特别策略训练

这个版本对应文件 [`trainsmallandMedium.py`](./trainsmallandMedium.py)，目标不是改掉 `rl_env3.py` 的业务约束，而是在完全保留原约束的前提下，专门为中小规模问题训练一个更稳的多智能体强化学习策略。

保留不变的内容：

- 图结构道路网络与最短路寻路
- 动态任务生成
- 车辆电量、载重、回仓补货
- 分时电价
- 拥堵导致的行驶时间变化
- 充电站排队与负荷压力
- 大任务协同拆分
- 地图迁移与外部 `map_path` 测试

这个文件专门改的内容：

- 只训练 `small` 和 `medium`
- 使用参数共享的多智能体 PPO
- 奖励函数更强调“紧急任务清空、低拥堵充电、减少空闲车、减少低电量卡死”
- 每个 episode 使用更短的仿真窗口，避免前期一次错误拖垮整局学习
- 每个 episode 随机切到不同时间段，让模型在训练时就看到早高峰、晚高峰、峰谷电价
- 默认带新地图迁移测试入口

## 1. 训练思路

`trainsmallandMedium.py` 里的环境子类叫 `SmallMediumSpecialistEnv`。

它和 `rl_env3.LogisticsEnv` 的关系是：

- 底层引擎还是原来的 `SimulationEngine`
- 路图还是原来的 `CityGraph`
- 任务、车辆、站点、协同任务逻辑全部复用
- 只重写了 `reset()`、`_apply_action()`、`_advance_world()`、`step()`

也就是说，这个版本的区别只在：

1. 训练策略
2. 奖励函数
3. episode 重置方式

默认短窗口设置：

- `small` 默认按 180 分钟窗口训练
- `medium` 默认按 300 分钟窗口训练
- 如果你想手动改，可以传 `--focused-episode-minutes`

## 2. 为什么更适合中小规模

中小规模下，任务数和车辆数都没有大规模那么多，训练时更怕两类问题：

- 前面几步决策错了，后面整段 rollout 都在“补锅”
- 模型学会“保守等待”或者“乱充电”，但局部看来奖励又不一定很差

所以这里专门加了三类设计：

- 短窗口 episode：更快重开，减少错误轨迹污染
- 高压任务奖励：优先学习处理快超时任务
- 充电纪律奖励：在低电量时鼓励补能，在高排队/高价格时抑制无效充电

## 3. 奖励函数重点

动作级奖励：

- 可执行任务存在时还 `WAIT`，扣分更明显
- 选到更紧急、更重、路程更合适的任务，奖励更高
- 低电量时选择充电会加分，但排队长、负荷高、电价高会减分
- 该回仓补货时回仓加分，不该回仓时乱回仓减分

团队级奖励：

- 新完成任务越多越好
- 新失败任务越少越好
- 紧急待处理任务数量下降会额外加分
- deadline pressure 下降会加分
- 排队压力、空闲车比例、低电量闲置车比例都会被惩罚
- 延误成本、充电成本增加会被惩罚

## 4. 30 万步推荐命令

```powershell
python trainsmallandMedium.py `
  --timesteps 300000 `
  --num-envs 4 `
  --scale-mix balanced_sm `
  --map-profile-mix robust `
  --feature-extractor attention `
  --day-start-mode peak_mix `
  --save-path models\rl_marl_small_medium_specialist_300k `
  --checkpoint-prefix models\marl_small_medium_checkpoint_300k `
  --evaluate-named-testmaps `
  --prepare-test-maps
```

如果你想更偏向小规模：

```powershell
python trainsmallandMedium.py --timesteps 300000 --scale-mix small_only
```

如果你想先小后中做课程学习：

```powershell
python trainsmallandMedium.py --timesteps 300000 --scale-mix curriculum_sm
```

## 5. 新地图迁移测试

脚本内置了两个命名测试地图：

- `models/newmap_small_testmap.json`
- `models/newmap_medium_testmap.json`

生成命令：

```powershell
python trainsmallandMedium.py --timesteps 1 --prepare-test-maps --test-map-scale both
```

训练完自动评估新地图：

```powershell
python trainsmallandMedium.py `
  --timesteps 300000 `
  --evaluate-named-testmaps `
  --prepare-test-maps
```

如果你已经有模型，想继续训练：

```powershell
python trainsmallandMedium.py `
  --resume models\rl_marl_small_medium_specialist_300k.zip `
  --timesteps 100000
```

## 6. 地图可迁移性说明

这个版本不是死记某一张图。

原因有三点：

- 观测使用相对位置、路程、时间、站点排队和价格特征，不依赖绝对节点编号
- 训练时混合不同 `map_profile`
- 训练和测试都支持外部 `map_path`，并且默认生成 `newmap_small_testmap` / `newmap_medium_testmap`

所以它可以迁移到新的中小规模城市图，而不是只会在原图上工作。

## 7. 建议你在答辩里怎么说

可以直接这么概括：

- 我们使用的是参数共享的多智能体强化学习
- 每辆车共享同一个策略网络，但按顺序为当前空闲车辆做决策
- 为了适配中小规模问题，我们重新设计了奖励函数
- 奖励重点放在紧急任务完成、缩短路径、减少延误、减少无效充电、降低站点拥堵
- 同时采用短窗口重置和跨时段训练，让模型不会因为早期失误持续崩掉，也能学到不同电价和拥堵时段下的调度策略

## 8. 文件清单

- 训练主文件：[`trainsmallandMedium.py`](./trainsmallandMedium.py)
- 原始环境：[`rl_env3.py`](./rl_env3.py)
- 迁移测试参考：[`evaluate_unseen_maps.py`](./evaluate_unseen_maps.py)

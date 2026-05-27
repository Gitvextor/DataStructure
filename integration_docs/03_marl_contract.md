# MARL 模块说明

## 1. 模块范围

本模块对应多智能体强化学习主线：

- `大作业物流车队/rl_env3.py`
- `大作业物流车队/train_rl3_v4.py`
- `大作业物流车队/trainsmallandMedium.py`
- `大作业物流车队/evaluate_unseen_maps.py`
- `大作业物流车队/models/best/rl_marl_scheduler_v1_best_recommended.zip`

当前推荐展示模型为：

```text
大作业物流车队/models/best/rl_marl_scheduler_v1_best_recommended.zip
```

## 2. 本次调整目标

本模块本次不要求重新训练，也不要求修改 PPO、奖励函数或多智能体逻辑。

只要求把 MARL 展示入口统一到固定地图和统一结果格式上。

## 3. 地图读取原则

必须明确：

> 模型文件本身不读取地图，地图由运行模型时创建的环境读取。

因此 MARL 展示和评估时，环境必须按规模统一读取：

| 规模 | 地图路径 |
| --- | --- |
| `small` | `lastMap/map_small_fixed.json` |
| `medium` | `lastMap/map_medium_fixed.json` |
| `large` | `lastMap/map_large_fixed.json` |

## 4. 逻辑边界

本次不改动以下内容：

- 参数共享多智能体 PPO 设计
- `LogisticsEnv` 的多车顺序决策机制
- 训练脚本主流程
- 现有模型权重文件
- 候选任务 / 候选站点编码思路

本次只要求：

- 推理入口支持固定地图
- 输出结果转为统一格式
- 能与 Gurobi 静态结果做 UI 对比

## 5. MARL 结果输出要求

MARL 结果应保存为可供 UI 直接读取的结构化结果。

建议字段至少包括：

- `method`
- `scale`
- `map_path`
- `completion_rate`
- `total_cost`
- `completed_tasks`
- `failed_tasks`
- `total_distance`
- `delay_cost`
- `charging_cost`
- `vehicle_routes`
- `task_results`
- `runtime`
- `history`

如果能够额外提供，建议再包含：

- 充电站负荷历史
- 任务完成时间
- 车辆状态时间序列

## 6. 展示层需要的 MARL 信息

UI 展示 MARL 时，重点需要读取和展示：

- 完成率
- 总成本
- 完成任务数
- 失败任务数
- 车辆路径
- 任务完成状态
- 充电站负荷
- 时间推进过程

## 7. 与 Gurobi 对比的要求

MARL 的结果输出字段必须尽量与 Gurobi 对齐，便于 UI 复用同一套读取逻辑。

最重要的对齐字段包括：

- `scale`
- `map_path`
- `completion_rate`
- `total_cost`
- `completed_tasks`
- `failed_tasks`
- `total_distance`
- `delay_cost`
- `charging_cost`
- `vehicle_routes`
- `runtime`

## 8. 演示口径要求

答辩或展示时应统一口径：

- MARL 不是读模型文件自带地图
- MARL 是在固定地图环境上做动态调度
- 与静态 Gurobi 对比时，地图输入一致
- 算法差异来自“动态决策方式”，不是地图不同

## 9. 验收标准

本模块联调完成后，应满足：

- MARL 能按 `small / medium / large` 读取固定地图
- 输出结果格式可被 UI 统一读取
- 可与 Gurobi 离线结果做同图对比

# 动态仿真与启发式模块说明

## 1. 模块范围

本模块对应当前项目中的动态仿真主线：

- `main.py`
- `simulation/engine.py`
- `simulation/generator.py`
- `strategies/nearest_first.py`
- `strategies/max_weight_first.py`
- `strategies/regret_insertion.py`
- `algorithms/`

## 2. 本次调整目标

本模块本次不修改启发式调度逻辑，也不重写仿真逻辑。

只要求完成两类统一：

- 统一地图输入
- 统一结果输出

## 3. 地图输入要求

动态仿真和启发式算法不得继续把“随机生成地图”作为最终展示入口。

后续运行应统一按规模读取：

| 规模 | 地图路径 |
| --- | --- |
| `small` | `lastMap/map_small_fixed.json` |
| `medium` | `lastMap/map_medium_fixed.json` |
| `large` | `lastMap/map_large_fixed.json` |

## 4. 算法逻辑约束

以下逻辑保持不变：

- `NEAREST`
- `MAX_WEIGHT`
- `REGRET`
- 仿真时间推进逻辑
- 车辆状态流转逻辑
- 任务生成与释放逻辑
- 充电站排队与更新逻辑

本次只允许围绕输入输出接口做联调，不允许借此重写启发式行为。

## 5. 结果输出要求

动态仿真结果应转成可由 UI 统一读取的结构化结果文件。

建议最少包含以下内容：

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

其中：

- `history` 用于折线图和动态趋势图展示
- `vehicle_routes` 用于轨迹图或路径图展示
- `task_results` 用于任务状态统计

## 6. 与 UI 的关系

UI 不应直接关心启发式算法内部怎么决策，而只读取：

- 这次运行使用的地图
- 这次运行得到的统一结果文件

这意味着动态仿真模块对 UI 的交付对象应是“结果文件”，而不是一堆内部对象。

## 7. 公平对比要求

为了与 MARL 和 Gurobi 公平比较，启发式算法必须满足：

- 与 MARL 使用同规模同地图
- 与 Gurobi 使用同规模同地图
- 输出可对齐的评价指标

## 8. 验收标准

本模块联调完成后，应满足：

- 三种启发式都能明确读取固定地图
- 结果文件字段与 MARL / Gurobi 尽量统一
- UI 可以基于同一种读取逻辑展示启发式结果

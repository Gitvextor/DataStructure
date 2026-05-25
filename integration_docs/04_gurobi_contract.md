# 静态 Gurobi 模块说明

## 1. 模块范围

本模块对应静态精确求解主线：

- `model_static3/main_simulation.py`
- `model_static3/graph_addchargemodel.py`
- `model_static3/task_simulator.py`
- `model_static3/fleet_model.py`
- `model_static3/gurobi_promoter.py`

## 2. 本次新增硬性要求

静态 Gurobi 求解也必须基于同一套 `small / medium / large` 固定地图运行，并把三个规模的结果保存到统一输出目录 `gurobiOutput/`，之后 UI 读取这些结果文件，与 MARL 动态求解结果做图表对比。

## 3. 地图读取要求

Gurobi 静态求解不能再单独使用另一套地图或临时生成地图。

必须统一读取：

```text
lastMap/map_small_fixed.json
lastMap/map_medium_fixed.json
lastMap/map_large_fixed.json
```

## 4. 输出目录要求

项目根目录下新增：

```text
gurobiOutput/
```

该目录专门保存 Gurobi 离线求解结果。

推荐结构：

```text
gurobiOutput/
├── gurobi_small_result.json
├── gurobi_medium_result.json
└── gurobi_large_result.json
```

如果需要，也可以附加：

```text
gurobiOutput/
├── gurobi_small_result.csv
├── gurobi_medium_result.csv
└── gurobi_large_result.csv
```

以及可选日志目录：

```text
gurobiOutput/
├── logs/
│   ├── gurobi_small.log
│   ├── gurobi_medium.log
│   └── gurobi_large.log
```

## 5. 运行方式要求

展示时不要求 UI 实时触发 Gurobi 求解。

推荐方式是：

1. 离线求解 `small`
2. 离线求解 `medium`
3. 离线求解 `large`
4. 将结果保存到 `gurobiOutput/`
5. UI 直接读取离线结果做展示

原因：

- 避免答辩现场求解耗时
- 避免许可证或求解环境不稳定
- 让 UI 更专注于展示而不是求解

## 6. Gurobi 结果字段要求

Gurobi 的结果文件建议至少包含：

- `method`
- `scale`
- `map_path`
- `solve_status`
- `objective_value`
- `total_cost`
- `completed_tasks`
- `failed_tasks`
- `completion_rate`
- `vehicle_routes`
- `vehicle_task_assignment`
- `total_distance`
- `delay_cost`
- `charging_cost`
- `runtime`

如静态模型能够提供，建议额外输出：

- 每辆车服务任务顺序
- 每个任务由哪辆车完成
- 每个任务开始服务时间
- 每个任务是否超时
- 每辆车总行驶距离
- 每辆车总耗电量

## 7. 与 MARL 对比的要求

Gurobi 和 MARL 进行 UI 对比时，必须保证：

- 同规模
- 同地图
- 尽量同一套核心指标

即：

- `small` 对 `small`
- `medium` 对 `medium`
- `large` 对 `large`

且地图路径应指向同一份 `lastMap` 文件。

## 8. 算法逻辑约束

本次不要求修改：

- Gurobi 建模思路
- 目标函数结构
- 约束定义逻辑
- 求解器使用方式

本次只要求在“输入地图”和“输出结果文件”层面统一。

## 9. 验收标准

本模块联调完成后，应满足：

- Gurobi 按三种规模读取 `lastMap/` 中固定地图
- 生成三份离线结果文件到 `gurobiOutput/`
- 结果字段足够支持 UI 和 MARL 对比展示

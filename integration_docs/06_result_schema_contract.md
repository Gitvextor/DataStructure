# 结果输出与接口格式说明

## 1. 文档目标

本文件用于统一动态算法、MARL 和 Gurobi 的结果字段口径，减少 UI 为不同算法分别写读取逻辑的成本。

## 2. 核心原则

不同算法内部逻辑可以不同，但输出给 UI 的结果字段尽量统一。

也就是说：

- 算法内部对象可以不同
- 结果文件对外字段尽量相同

## 3. 建议统一字段

建议所有方法的结果文件都尽量包含以下字段：

| 字段 | 含义 |
| --- | --- |
| `method` | 方法名称，例如 `MARL-PPO` / `GUROBI` / `NEAREST` |
| `scale` | `small` / `medium` / `large` |
| `map_path` | 使用的固定地图文件路径 |
| `completion_rate` | 完成率 |
| `total_cost` | 总成本 |
| `completed_tasks` | 完成任务数 |
| `failed_tasks` | 失败任务数 |
| `total_distance` | 总行驶距离 |
| `delay_cost` | 延误成本 |
| `charging_cost` | 充电成本 |
| `vehicle_routes` | 车辆路径 |
| `task_results` | 任务结果 |
| `runtime` | 运行时间或求解时间 |

## 4. 可扩展字段

如果某些方法能额外输出，建议补充：

- `history`
- `objective_value`
- `solve_status`
- `vehicle_task_assignment`
- `station_load_history`
- `vehicle_state_history`

说明：

- `history` 更适合动态仿真
- `objective_value` 和 `solve_status` 更适合 Gurobi
- UI 读取时应把这些视为可选字段，而不是强依赖字段

## 5. 推荐输出目录规范

### 5.1 固定地图目录

```text
lastMap/
```

### 5.2 Gurobi 输出目录

```text
gurobiOutput/
```

### 5.3 动态结果目录

动态结果可继续保留在项目原输出目录中，但建议后续形成统一命名规则。

推荐命名风格示例：

```text
output/
├── nearest_small_result.json
├── marl_medium_result.json
└── regret_large_result.json
```

## 6. 统一文件流转

建议最终统一为：

```text
1. 读取固定地图
2. 运行算法
3. 输出统一结果文件
4. UI 读取统一结果文件
5. UI 进行对比展示
```

## 7. UI 读取逻辑建议

UI 不应写成“按算法类型分别解析完全不同的结构”。

更合理的方式是：

- 先读取统一字段
- 再按是否存在可选字段扩展展示

例如：

- 如果存在 `history`，就画折线图
- 如果存在 `objective_value`，就显示 Gurobi 求解目标值
- 如果存在 `station_load_history`，就画站点负荷图

## 8. 推荐 JSON 组织思路

结果文件建议至少包含三层信息：

### 8.1 元信息

- 方法名
- 规模
- 地图路径
- 运行时间

### 8.2 核心指标

- 完成率
- 总成本
- 完成任务数
- 失败任务数
- 总距离
- 延误成本
- 充电成本

### 8.3 明细信息

- 车辆路径
- 任务结果
- 历史时间序列

## 9. 验收标准

结果接口完成后，应满足：

- UI 能用同一套主读取逻辑读取不同算法结果
- Gurobi 与 MARL 至少在关键指标字段上对齐
- 地图路径字段能明确指向 `lastMap/` 中固定地图

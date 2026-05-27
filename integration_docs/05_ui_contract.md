# UI 联调模块说明

## 1. 模块范围

本模块对应当前展示层：

- `gui_main.py`
- `main_ui.ui`
- `ui_main.py`
- `visualization/`

## 2. 总体要求

UI 不做大改，尽量保持现有风格和布局结构。

本次只增加必要的联调能力，不以重新设计界面为目标。

## 3. UI 新增功能要求

### 3.1 地图规模选择

UI 中保留或新增规模选择：

```text
small / medium / large
```

并自动映射到固定地图：

| UI 选择 | 实际地图路径 |
| --- | --- |
| `small` | `lastMap/map_small_fixed.json` |
| `medium` | `lastMap/map_medium_fixed.json` |
| `large` | `lastMap/map_large_fixed.json` |

### 3.2 算法选择

UI 中算法选择应至少包含：

```text
NEAREST
MAX_WEIGHT
REGRET
MARL-PPO
GUROBI
```

也可以在界面展示层分成两类：

| 类型 | 方法 |
| --- | --- |
| 动态仿真 | `NEAREST` / `MAX_WEIGHT` / `REGRET` / `MARL-PPO` |
| 静态优化 | `GUROBI` |

### 3.3 Gurobi 结果读取

UI 不要求实时调用 Gurobi。

更稳妥的方式是直接读取：

```text
gurobiOutput/gurobi_small_result.json
gurobiOutput/gurobi_medium_result.json
gurobiOutput/gurobi_large_result.json
```

## 4. UI 文件读取范围

UI 后续应统一读取三类文件：

### 4.1 地图文件

来自：

```text
lastMap/
```

### 4.2 静态 Gurobi 结果

来自：

```text
gurobiOutput/
```

### 4.3 动态算法结果

来自动态仿真与 MARL 统一输出的结果文件。

## 5. 建议展示内容

### 5.1 指标卡片

用于展示当前选择算法和规模下的核心指标：

- 完成率
- 总成本
- 完成任务数
- 失败任务数
- 总行驶距离
- 延误成本
- 充电成本
- 运行时间 / 求解时间

### 5.2 雷达图

建议对比指标：

- 完成率
- 总成本
- 总行驶距离
- 失败任务数
- 延误成本
- 充电成本
- 运行时间

说明：

- 雷达图展示前建议做归一化
- 需要考虑“越大越好”和“越小越好”指标方向不同

### 5.3 柱状图

适合展示：

- 不同算法完成率对比
- 不同算法总成本对比
- 不同算法失败任务数对比

### 5.4 折线图 / 时间动态图

适合展示动态算法的时间推进过程：

- 随时间变化的完成任务数
- 随时间变化的待处理任务数
- 随时间变化的充电站负荷
- 车辆运行轨迹

### 5.5 路径地图图

适合展示：

- Gurobi 静态规划路径
- MARL 实际动态调度路径
- 不同车辆的任务服务顺序

## 6. UI 与算法模块的边界

UI 不负责：

- 训练模型
- 修改调度策略
- 修改 Gurobi 建模

UI 只负责：

- 读取地图文件
- 读取结果文件
- 根据统一字段做图表展示

## 7. 联调优先原则

UI 联调时优先保证：

- 地图能读
- 结果能读
- 图表能正常画

次优先才是：

- 动画更细致
- 布局更花哨

## 8. 验收标准

本模块联调完成后，应满足：

- 可按 `small / medium / large` 选择固定地图
- 可切换 `NEAREST / MAX_WEIGHT / REGRET / MARL-PPO / GUROBI`
- 可读取 Gurobi 离线结果
- 可读取动态结果
- 可完成静态 vs 动态图表对比
- 原有界面风格基本保持不变

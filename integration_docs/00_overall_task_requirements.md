# 固定地图 + MARL + Gurobi + UI 联调总体任务说明

## 1. 文档目的

本目录用于记录本项目下一阶段的联调任务说明、架构要求和接口约束。

本批文档的目标不是解释算法原理，也不是提供具体代码实现，而是统一后续开发口径，确保：

- 不改动现有算法核心逻辑
- 不重写原有 `README.md`、`技术报告.md` 等历史文档
- 只围绕固定地图、输入输出格式、结果文件结构、UI 联调规范做整理

## 2. 总体目标

本次调整的目标不是重新训练模型，也不是重构整个项目，而是统一整个项目的实验输入、结果输出和展示入口。

最终要达到的状态是：

> 所有算法都读取同一套固定地图，所有结果都保存为统一格式，UI 只负责读取地图与结果文件，并进行可视化对比展示。

涉及方法分为三类：

| 方法类型 | 代表 |
| --- | --- |
| 启发式算法 | `NEAREST` / `MAX_WEIGHT` / `REGRET` |
| 动态强化学习算法 | `MARL-PPO` |
| 静态优化算法 | `Gurobi` |

## 3. 本次调整的核心原则

### 3.1 算法逻辑不变

本次联调不以修改算法决策逻辑为目标。

原则上：

- 启发式算法逻辑不改
- MARL 模型结构和训练逻辑不改
- Gurobi 建模求解逻辑不改

允许调整的重点仅限于：

- 固定地图读取入口
- 统一输入参数格式
- 统一结果输出格式
- 统一目录结构
- UI 读取结果文件的接口约定

### 3.2 固定地图作为统一实验输入

后续展示、实验对比、答辩演示都必须建立在同一套固定地图上，而不是运行时随机生成地图。

### 3.3 Gurobi 结果离线保存

Gurobi 不要求在 UI 中实时求解。

更稳妥的展示方式是：

- 先离线求出 `small` / `medium` / `large`
- 结果保存到 `gurobiOutput/`
- UI 直接读取结果文件进行展示与对比

### 3.4 UI 保持原有风格

当前 UI 的深蓝工业风、布局结构、主要操作方式尽量保持不变。

本次只增加必要功能：

- 地图规模选择
- 算法选择补全
- 固定地图与结果文件读取
- Gurobi 与 MARL 的图表对比展示

## 4. 统一目录要求

项目后续应新增并统一使用以下目录：

```text
lastMap/
gurobiOutput/
integration_docs/
```

说明如下：

- `lastMap/`
  用于保存最终展示和对比使用的小、中、大固定地图
- `gurobiOutput/`
  用于保存 Gurobi 离线求解结果
- `integration_docs/`
  用于保存本次新增的架构说明和模块接口文档

## 5. 统一工作流

建议后续联调按照下面的文件流转过程进行：

```text
1. 生成并保存固定地图
   lastMap/map_small_fixed.json
   lastMap/map_medium_fixed.json
   lastMap/map_large_fixed.json

2. 动态算法读取 lastMap 中对应地图运行
   包括：
   - NEAREST
   - MAX_WEIGHT
   - REGRET
   - MARL-PPO

3. 静态 Gurobi 读取同一套 lastMap 地图运行

4. Gurobi 结果离线保存到 gurobiOutput/
   - gurobi_small_result.json
   - gurobi_medium_result.json
   - gurobi_large_result.json

5. MARL 与启发式结果按统一格式输出

6. UI 统一读取：
   - lastMap 中的地图
   - gurobiOutput 中的静态结果
   - 动态仿真结果文件

7. UI 展示：
   - 地图
   - 车辆路径
   - 指标卡片
   - 雷达图 / 柱状图 / 折线图
```

## 6. 与现有工程的对应关系

当前代码仓库中，与本次联调最相关的现有模块如下：

### 6.1 动态仿真主线

- `main.py`
- `gui_main.py`
- `simulation/engine.py`
- `simulation/generator.py`
- `strategies/`
- `algorithms/`

### 6.2 MARL 主线

- `大作业物流车队/rl_env3.py`
- `大作业物流车队/train_rl3_v4.py`
- `大作业物流车队/trainsmallandMedium.py`
- `大作业物流车队/evaluate_unseen_maps.py`
- `大作业物流车队/models/best/rl_marl_scheduler_v1_best_recommended.zip`

### 6.3 静态 Gurobi 主线

- `model_static3/main_simulation.py`
- `model_static3/graph_addchargemodel.py`
- `model_static3/task_simulator.py`
- `model_static3/fleet_model.py`
- `model_static3/gurobi_promoter.py`

### 6.4 UI 展示主线

- `gui_main.py`
- `main_ui.ui`
- `ui_main.py`
- `visualization/`

## 7. 分模块文档索引

本目录下其余文档分别对应：

- [01_fixed_map_contract.md](./01_fixed_map_contract.md)
- [02_dynamic_heuristic_contract.md](./02_dynamic_heuristic_contract.md)
- [03_marl_contract.md](./03_marl_contract.md)
- [04_gurobi_contract.md](./04_gurobi_contract.md)
- [05_ui_contract.md](./05_ui_contract.md)
- [06_result_schema_contract.md](./06_result_schema_contract.md)

## 8. 一句话结论

这次任务的本质不是“重写算法”，而是：

> 建立统一固定地图目录 `lastMap/`，让启发式、MARL 和 Gurobi 都读取同一套 `small / medium / large` 地图；让 Gurobi 结果离线保存到 `gurobiOutput/`；让 UI 保持原风格，只新增地图选择、算法选择、结果读取和图表对比能力。

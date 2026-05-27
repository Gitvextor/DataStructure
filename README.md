# 新能源车队协同调度作业项目总览

## 1. 项目简介

本项目围绕“新能源车队协同调度”展开，整体上不是单一算法程序，而是一个同时包含：

- 动态在线调度仿真
- 元启发式 / 超启发式调度算法
- 强化学习策略接入
- 参数共享式多智能体强化学习训练与泛化测试
- 基于 Gurobi 的静态全局求解
- GUI 可视化与实验结果展示

的综合课程作业工程。

从代码结构上看，项目实际上分成三条主线：

1. `main.py + simulation/ + strategies/ + algorithms/ + visualization/`
   这条线负责“动态场景下的在线调度仿真、算法对比、UI 展示”。
2. `optimization/` 与 `model_static3/`
   这两部分负责“静态全局已知任务场景下的 benchmark/精确求解/元启发式求解”。
3. `大作业物流车队/`
   这是一套独立保留的 MARL 训练与技术文档工程，负责“参数共享式多智能体 PPO 训练、续训、特征提取器实验、中小规模专门训练、陌生地图泛化测试”。

可以把它理解为：

- 动态系统负责回答“订单实时到来时，怎么调度更好”
- 静态系统负责回答“如果上帝视角提前知道全部订单，理论上或近似上能做到多好”

---

## 2. 项目总体架构

```text
用户入口
├─ 命令行入口: main.py
├─ 图形界面入口: gui_main.py
└─ 静态精确求解入口: model_static3/main_simulation.py

动态调度主线
├─ config.py                         全局参数
├─ models/                          图、车辆、任务、充电站基础对象
├─ simulation/                      仿真引擎、任务生成、协同拆单
├─ strategies/                      基础规则策略
├─ algorithms/                      在线 RL 推理接入 / 元启发式 / 超启发式
├─ evaluation/                      成本评分与实验对比
└─ visualization/                   静态图表 + 动态 HTML 看板

静态求解主线
├─ optimization/                    动态主线配套的 Gurobi / IMODE benchmark
└─ model_static3/                   独立静态建模、地图、车队、任务、纯 Gurobi 全局求解

MARL 训练主线
└─ 大作业物流车队/                  参数共享式多智能体 PPO、技术报告、训练脚本、测试地图、模型与日志
```

---

## 3. 主要功能分层

### 3.1 动态在线调度层

核心思想：订单在仿真过程中逐步生成，系统按时间步推进，在每个决策时刻为当前空闲车辆分配任务或分配补能动作。

主要流程：

1. `SimulationEngine` 初始化城市图、车辆、充电站、任务生成器
2. `TaskGenerator` 按泊松过程生成新任务
3. `SimulationEngine` 更新车辆状态、充电站状态、超时任务
4. 调用规则策略 / 元启发式 / 超启发式 / RL 策略做在线派单
5. `evaluation.scoring` 计算成本、完成率、延误等指标
6. `visualization/` 与 `gui_main.py` 输出地图、曲线、雷达图、动态看板

### 3.2 协同拆单层

核心思想：当某个任务重量超过单车能力时，不是直接判为不可做，而是通过协同调度把大单拆成多个“影子任务”，再分配给多辆车协同完成。

这部分主要由：

- `simulation/cooperative_scheduler.py`
- `models/task.py`
- `simulation/engine.py`

共同完成。

### 3.3 元启发式 / 超启发式层

这部分主要服务于动态调度主线：

- 元启发式：直接搜索“当前时刻的较优派单”
- 超启发式：不是直接解问题，而是在多个低层启发式/元启发式之间做选择

当前代码中：

- 元启发式目录在 `algorithms/metaheuristics/`
- 超启发式目录在 `algorithms/hyperheuristics/`
- 真正接入仿真调度入口的是 `simulation/engine.py`

### 3.4 强化学习层

这一层现在应拆成两部分理解：

1. 根目录 `algorithms/rl_agent.py`
   负责把训练好的 PPO 模型接到动态仿真引擎里做在线推理。
2. `大作业物流车队/`
   负责完整的多智能体强化学习训练、续训、评估和技术文档。

其中 `大作业物流车队/` 不是简单的“单智能体 RL 脚本”，而是一套参数共享式多智能体强化学习子工程，核心特点是：

- 每辆车视为一个智能体
- 所有车辆共享同一套 PPO 策略网络
- 环境按顺序让当前空闲车辆逐个决策
- 一轮车辆决策结束后，仿真世界再推进一个时间步
- 训练时不直接喂绝对节点编号，而使用图导出的相对特征、候选任务集、候选站点集
- 支持随机地图训练与陌生地图泛化测试

因此，这个项目里“RL”已经不仅是推理接入，而是包含了完整的 MARL 训练路线。

### 3.5 静态全局求解层

项目中有两套静态求解思路：

1. `optimization/`
   面向动态主线生成的任务，提供：
   - `gurobi_solver.py`：拉格朗日松弛 + Gurobi 子问题求解
   - `imode_solver.py`：IMODE 差分进化元启发式

2. `model_static3/`
   这是一套相对独立的“静态大作业模型”：
   - 自建地图与充/换电站模型
   - 自建静态任务批量生成器
   - 自建车队模型
   - `gurobi_promoter.py` 进行 Gurobi 全局优化

因此，`model_static3/` 更像一份独立的静态精确求解专题实现。

### 3.6 UI 与可视化层

项目有两种展示方式：

- `gui_main.py + main_ui.ui + ui_main.py`
  PyQt5 桌面界面，适合课堂演示和交互展示
- `visualization/dynamic_visualizer.py`
  生成 HTML 动态看板

另外还有 `visualization/plotter.py` 负责输出地图、历史曲线、成本构成、雷达图、对比图等静态图形。

---

## 4. 目录与文件功能结构

## 根目录文件

| 文件 | 作用 |
| --- | --- |
| `main.py` | 项目主命令行入口；运行单次仿真、对比实验、Gurobi benchmark、IMODE benchmark，并生成输出图表 |
| `gui_main.py` | PyQt5 图形界面主程序；把仿真结果嵌入地图、雷达图和动态 HTML 页面 |
| `main_ui.ui` | Qt Designer 设计的原始 UI 布局文件 |
| `ui_main.py` | 由 `main_ui.ui` 转换生成的 PyQt 界面代码 |
| `config.py` | 全局参数中心，统一管理仿真时长、车辆参数、任务参数、成本参数、实验规模等 |
| `requirements.txt` | 依赖说明，核心依赖包含 `numpy`、`matplotlib`，可选依赖包含 `stable_baselines3`、`gurobipy` |
| `接口模板.txt` | 给算法组员的统一策略接口模板，说明如何向引擎返回派单指令 |
| `文件结构.txt` | 早期的目录结构说明草稿 |

## `models/` 基础对象层

| 文件 | 作用 |
| --- | --- |
| `models/graph.py` | 动态仿真使用的城市路网模型；支持有向图、单双向道路、道路等级、拥堵系数、最短路、动态路况更新时间 |
| `models/vehicle.py` | 动态仿真中的车辆模型；维护电量、载重、位置、状态、补能成本估计、任务插入成本、任务可行性判断 |
| `models/task.py` | 动态仿真中的任务模型；包含任务状态、时限、完成/失败逻辑，以及协同拆单所需的父任务/影子任务机制 |
| `models/station.py` | 充电/换电站模型；支持 RS/BSS 两类站点、排队、服务时间、服务费用、补能队列管理 |
| `models/__init__.py` | 模型对象导出入口 |

## `simulation/` 动态仿真层

| 文件 | 作用 |
| --- | --- |
| `simulation/engine.py` | 整个动态系统核心；负责时间推进、任务生成、车辆更新、充电站更新、超时检测、协同拆单、策略调用、统计与结果汇总 |
| `simulation/generator.py` | 随机任务生成器；按泊松过程生成动态订单，也支持批量任务生成 |
| `simulation/cooperative_scheduler.py` | 大单协同调度器；识别超载任务、拆成影子任务、按可行性和插入成本分配给多车 |
| `simulation/__init__.py` | 仿真模块导出入口 |

## `strategies/` 基础规则策略层

| 文件 | 作用 |
| --- | --- |
| `strategies/nearest_first.py` | 最近优先策略；优先给车辆分配最近可行任务，也包含低电量时的补能逻辑 |
| `strategies/max_weight_first.py` | 最大重量优先策略；优先处理重量大的任务，再为其匹配合适车辆 |
| `strategies/regret_insertion.py` | 遗憾值插入策略；计算任务若此刻不分配的“后悔值”，优先调度高 regret 任务 |
| `strategies/__init__.py` | 策略导出入口 |

说明：
`nearest_first.py` 中保留了部分历史版本/重复实现片段，当前主要由 `simulation/engine.py` 调用其暴露的 `dispatch_nearest_first` 接口。

## `algorithms/` 算法扩展层

### `algorithms/rl_agent.py`

| 文件 | 作用 |
| --- | --- |
| `algorithms/rl_agent.py` | RL 策略接入文件；加载 PPO 模型，把当前系统状态编码为 observation，再输出派单动作 |

### `大作业物流车队/` 多智能体强化学习子工程

这一目录是项目里与 MARL 直接相关的核心补充，建议把它视为“训练与研究工作区”。

| 文件 | 作用 |
| --- | --- |
| `大作业物流车队/rl_env3.py` | 参数共享式多智能体 RL 环境 `LogisticsEnv`；把多车协同调度转成兼容 Gym/SB3 的顺序决策流程 |
| `大作业物流车队/train_rl3_v4.py` | 主训练入口；训练多智能体 PPO，支持多规模混合训练、多地图 profile、attention 特征提取器、checkpoint 与续训 |
| `大作业物流车队/trainsmallandMedium.py` | 面向中小规模场景的专门训练脚本；定义 `SmallMediumSpecialistEnv`，强化短窗训练、紧急任务清理和补能纪律 |
| `大作业物流车队/evaluate_unseen_maps.py` | 在陌生地图上评估训练好的 PPO/MARL 模型，验证泛化能力 |
| `大作业物流车队/continue_train.py` / `resume_train.py` | 续训与训练恢复脚本 |
| `大作业物流车队/generate_map.py` | 生成训练或测试地图 |
| `大作业物流车队/README.md` / `README2.md` / `技术报告.md` / `README_针对中小规模的特别策略训练.md` | 多智能体强化学习设计说明、技术报告、实验说明和训练建议 |
| `大作业物流车队/models/` | 保存 MARL/PPO 模型、checkpoint、测试地图和推荐最终模型 |
| `大作业物流车队/logs*` | TensorBoard 训练日志与多轮实验记录 |

这套子工程的关键实现点包括：

- `LogisticsEnv`
  把“多辆车共同调度”转成“共享策略逐车决策”的 Gym 环境。
- `FleetFeatureExtractor`
  将全局状态、当前车辆、候选任务、候选站点、动作 mask 分块编码后融合。
- `AttentionFleetFeatureExtractor`
  用 attention 代替简单池化，增强候选任务/站点之间的关系建模。
- `SmallMediumSpecialistEnv`
  专门面向 `small` 和 `medium` 规模做 focused-window 训练。

### `algorithms/metaheuristics/` 元启发式

| 文件 | 作用 |
| --- | --- |
| `genetic_algorithm.py` | 遗传算法派单器；编码任务到车辆的分配关系，通过选择、交叉、变异搜索较优派单 |
| `simulated_annealing.py` | 模拟退火派单器；从初始解出发做邻域扰动并按温度机制接受新解 |
| `particle_swarm.py` | 粒子群派单器；把任务分配编码为粒子并做群体搜索 |
| `ant_colony.py` | 蚁群派单器；通过信息素和启发函数构造任务-车辆分配方案 |
| `__init__.py` | 元启发式算法导出入口 |

### `algorithms/hyperheuristics/` 超启发式

| 文件 | 作用 |
| --- | --- |
| `simple_hyper.py` | 简化版超启发式；在基础策略和元启发式之间做选择 |
| `optimized_hyper.py` | 增强版超启发式；加入启发式包装、成功率统计、自适应选择器、GA 式训练入口 |
| `__init__.py` | 超启发式算法导出入口 |

### `algorithms/models/`

| 文件 | 作用 |
| --- | --- |
| `rl_best_continuous_scheduler.zip` | 预训练 PPO 模型 |
| `map_config.json` | RL 推理时使用的地图配置 |

## `optimization/` 动态主线配套的静态 benchmark

| 文件 | 作用 |
| --- | --- |
| `gurobi_solver.py` | 拉格朗日松弛 + Gurobi 静态求解器；把动态仿真生成的任务转成上帝视角 benchmark |
| `imode_solver.py` | IMODE 静态元启发式求解器；使用随机键编码 + 差分进化搜索静态任务全局解 |
| `__init__.py` | 求解器导出入口 |

说明：
这一层主要服务于 `main.py` 中“动态结果 vs 静态 benchmark”的对比分析。

## `evaluation/` 评价与实验层

| 文件 | 作用 |
| --- | --- |
| `scoring.py` | 成本函数与评分函数；计算距离成本、补能成本、延误惩罚、失败惩罚、完成率等指标 |
| `comparison.py` | 多策略、多规模实验对比；批量运行仿真并生成汇总统计 |
| `__init__.py` | 评价模块导出入口 |

## `visualization/` 可视化层

| 文件 | 作用 |
| --- | --- |
| `plotter.py` | Matplotlib 静态图表中心；生成城市地图、车辆轨迹、成本构成、仿真历史、性能仪表板、雷达图等 |
| `dynamic_visualizer.py` | Pyecharts 动态看板；基于仿真历史输出 HTML 动态调度大屏 |
| `warehouse.png` / `charging.png` / `van.png` / `goods.png` | 界面和图表使用的图标资源 |
| `__init__.py` | 可视化模块导出入口 |

## `model_static3/` 独立静态建模与精确求解专题

| 文件 | 作用 |
| --- | --- |
| `main_simulation.py` | 这一套静态模型的独立入口；生成/加载地图、生成静态任务、调用 Gurobi 精确求解并打印结果 |
| `graph_addchargemodel.py` | 静态版城市图模型；支持 Depot/Task/RS/BSS 混合节点、分时电价、路况高峰、路网存取、最短路与网络统计 |
| `fleet_model.py` | 静态版车队模型；定义 `ElectricVehicle` 和 `Fleet`，管理车辆异构电池、能耗和载重 |
| `task_simulator.py` | 静态任务生成器；一次性生成全局已知任务，带 ready time 和 time window end |
| `gurobi_promoter.py` | 纯 Gurobi 静态全局求解器；建立车辆-任务-路径-电量-迟到约束模型，并解析最终路线与补能事件 |
| `city_map.json` | 已生成的静态地图数据 |
| `拆分大单.txt` | 针对大单拆分与 Gurobi 建模的实验/草稿说明文件 |

说明：
这一部分与动态主线共享“新能源车队调度”主题，但实现上相对独立，更像一套专门用于静态优化展示的子项目。

## `大作业物流车队/` MARL 训练与技术文档专题

| 文件 | 作用 |
| --- | --- |
| `main.py` | 该子工程自己的运行入口 |
| `config.py` | MARL 子工程独立配置，包含训练环境和奖励相关参数 |
| `rl_env3.py` | 多智能体顺序决策环境，核心环境类为 `LogisticsEnv` |
| `train_rl3_v4.py` | 当前最核心的参数共享式多智能体 PPO 主训练脚本 |
| `trainsmallandMedium.py` | 中小规模专门训练脚本，核心环境类为 `SmallMediumSpecialistEnv` |
| `evaluate_unseen_maps.py` | 陌生地图泛化评估脚本 |
| `continue_train.py` / `resume_train.py` | 模型续训脚本 |
| `generate_map.py` | 训练/测试地图生成脚本 |
| `README.md` / `README2.md` / `技术报告.md` | MARL 设计说明、交接说明与实验分析文档 |
| `models/rl_marl_scheduler_*.zip` | 多轮训练得到的 MARL 最终模型 |
| `models/marl_checkpoint_*.zip` | 训练中间 checkpoint |
| `models/newmap_*_testmap.json` | 泛化测试使用的新地图 |
| `logs/`、`logs_v2/`、`logs_v3/`、`logs_v4/` | 不同阶段训练日志 |

说明：
这个目录保留了课程作业中关于“多智能体强化学习”的完整细节，因此在介绍项目总体结构时，应该把它视作与 `model_static3/` 同等级的重要专题目录。

## `output/`

用于保存运行结果，例如：

- `result_dynamic.json`
- `result_gurobi.json`
- `result_imode.json`
- 各类地图、曲线、雷达图、对比图
- `dynamic_dashboard.html`

---

## 5. 三类算法在项目中的位置

### 5.1 基础启发式

- `NEAREST`
- `MAX_WEIGHT`
- `REGRET`

入口在：

- `strategies/`
- `simulation/engine.py`

### 5.2 元启发式

- `genetic_algorithm.py`
- `simulated_annealing.py`
- `particle_swarm.py`
- `ant_colony.py`
- `optimization/imode_solver.py`

其中：

- `algorithms/metaheuristics/` 面向动态时刻的在线派单
- `optimization/imode_solver.py` 面向静态全局问题

### 5.3 超启发式

- `algorithms/hyperheuristics/simple_hyper.py`
- `algorithms/hyperheuristics/optimized_hyper.py`

作用是：
不是直接做派单，而是在多个低层策略/元启发式之间选择当前更合适的一个。

### 5.4 强化学习

- `algorithms/rl_agent.py`
- `algorithms/models/rl_best_continuous_scheduler.zip`
- `大作业物流车队/rl_env3.py`
- `大作业物流车队/train_rl3_v4.py`
- `大作业物流车队/trainsmallandMedium.py`

作用是：
这一层分成“推理接入”和“完整 MARL 训练”两部分。

- 根目录 `algorithms/rl_agent.py` 负责把训练好的 PPO 模型接回仿真引擎进行在线决策。
- `大作业物流车队/` 负责真正的参数共享式多智能体强化学习训练。

其中多智能体部分的核心范式是：

- 参数共享式 MARL
- PPO 为主训练算法
- 支持普通 MLP 特征提取器与 attention 特征提取器
- 支持随机地图训练、课程训练、中小规模专门训练、陌生地图测试

### 5.5 Gurobi 静态精确求解

- `optimization/gurobi_solver.py`
- `model_static3/gurobi_promoter.py`

两者区别：

- `optimization/gurobi_solver.py` 更偏“动态系统的静态 benchmark 配套求解器”
- `model_static3/gurobi_promoter.py` 更偏“独立静态全局优化主模块”

---

## 6. 运行入口建议

### 命令行动态仿真

```bash
python main.py --strategy REGRET --scale large
python main.py --compare --scales small medium large
python main.py --gurobi --scale small
```

### 图形界面演示

```bash
python gui_main.py
```

### 独立静态 Gurobi 求解

```bash
cd model_static3
python main_simulation.py
```

### 多智能体强化学习训练

```bash
cd 大作业物流车队
python train_rl3_v4.py --timesteps 300000 --num-envs 2 --save-path models\rl_marl_scheduler_v1_300k
```

### 中小规模专门 MARL 训练

```bash
cd 大作业物流车队
python trainsmallandMedium.py --timesteps 300000 --num-envs 4 --scale-mix balanced_sm
```

---

## 7. 项目当前最值得注意的特点

- 这不是单一算法仓库，而是“仿真平台 + 算法集合 + benchmark + UI”的综合工程。
- 动态主线、静态主线和 MARL 训练主线并存。
- 静态部分实际有两套实现，而强化学习部分也同时包含“根目录推理接入”和“`大作业物流车队/` 完整训练子工程”两层。
- 协同拆单是项目里的一个亮点，体现了多车协同而不是单车独立配送。
- UI、静态图表、动态 HTML 看板都已经接入，适合课程答辩展示。
- 部分策略文件中保留了实验性代码或旧版本片段，整体更偏“课程研发过程产物”，不是完全工业级整理版。

---

## 8. 一句话总结

这份作业的本质，是一个围绕新能源车队调度问题构建的“多方法综合实验平台”：

- 用 `simulation/` 做动态在线仿真
- 用 `strategies/ + algorithms/` 放不同调度算法
- 用 `大作业物流车队/` 做参数共享式多智能体强化学习训练、泛化测试和技术文档沉淀
- 用 `optimization/ + model_static3/` 做静态全局 benchmark 和精确求解
- 用 `gui_main.py + visualization/` 做可视化展示

如果后续还要继续整理，最适合再往下做的工作是：

1. 补一个“算法清单与对比表”
2. 补一个“运行截图/结果示意”
3. 清理重复/历史残留代码并统一接口

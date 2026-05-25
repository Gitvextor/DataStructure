# 新能源物流车队协同调度全局报告

生成时间：2026-05-12

## 1. 项目目标

本项目模拟一个中央仓库管理者调度新能源物流车队。车辆需要在城市图结构路网上完成动态出现的配送任务，同时考虑：

- 车辆数量有限。
- 每辆车电量上限为 80。
- 每辆车单趟载重上限为 260。
- 车辆可回中央仓库重新装货。
- 只能在中央仓库补货，不能在其他地点虚空装货。
- 电量不足时需要前往充电站或换电站补能。
- 充电站有排队和负荷压力。
- 少量超大任务用于展示多车协同。
- 支持 small / medium / large 三种规模。
- 将动态策略与 Gurobi 静态上帝视角结果做对比。

## 2. 当前统一参数

| 规模 | 车辆数 | 电量上限 | 单趟载重上限 | 充电站插头 | 任务数 | 时间窗口 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | 5 | 80 | 260 | 2 | 24 | 6h |
| medium | 10 | 80 | 260 | 8 | 45 | 12h |
| large | 16 | 80 | 260 | 8 | 72 | 24h |

### UI 参数设置速查

如果你在界面里手动切换规模和车辆参数，可以直接按下面设置：

| UI 规模选项 | 应设置车辆数 | 电量上限 | 载重上限 | 推荐说明 |
| --- | ---: | ---: | ---: | --- |
| small | 5 | 80 | 260 | 小地图，任务窗口约 6 小时 |
| medium | 10 | 80 | 260 | 中地图，任务窗口约 12 小时 |
| large | 16 | 80 | 260 | 大地图，任务窗口约 24 小时 |

简单记忆：`small=5辆车`，`medium=10辆车`，`large=16辆车`；三种规模都保持 `电量80`、`载重260`。

其他关键参数：

| 参数 | 当前值 | 说明 |
| --- | ---: | --- |
| 车辆速度 | 48 km/h | 接近城市物流车上限，不夸张 |
| 任务存活时间 | 255 min | 约 3~4 小时，给远距离与充电排队留弹性 |
| 动态任务生成率 | 0.20 | large 可生成 50+ 任务 |
| 超大协同任务概率 | 0.05 | 偶尔生成超过单车载重的任务 |
| 充电速率 | 1.2 | 保持相对现实 |

## 3. 算法结果汇总

| 方法 | small | medium | large | 说明 |
| --- | ---: | ---: | ---: | --- |
| NEAREST | 90.00% | 75.86% | 70.00% | 基线算法，用于对照 |
| MAX_WEIGHT | 100.00% | 75.86% | 67.14% | 基线算法，用于对照 |
| REGRET | 100.00% | 75.86% | 67.14% | 基线算法，用于对照 |
| HYPER_HEURISTIC | 100.00% | 94.74% | 91.89% | 超启发式，三规模均超过 80% |
| MARL-PPO | 100.00% | 100.00% | 100.00% | 已对齐长时段任务释放 |
| GUROBI | 91.67% | 91.11% | 93.06% | 静态上帝视角，多趟回仓补货模型 |

## 4. 长时段检查

MARL 已经不是之前的 390min 提前结束：

| 规模 | 任务数 | 最晚任务生成 | 动画最后时间 |
| --- | ---: | ---: | ---: |
| small | 24 | 355min | 375min |
| medium | 45 | 715min | 760min |
| large | 72 | 1435min | 1480min |

large 已覆盖 24h 任务窗口，可以展示全天电价与路况变化。

## 5. Gurobi 修正说明

原 Gurobi 静态模型问题：

```text
每辆车最多出仓一次
每辆车整个规划期总任务重量 <= 260kg
```

这和动态算法规则不一致，因为动态算法允许：

```text
送一趟 -> 回中央仓库 -> 重新装货 -> 再送一趟
```

当前已修正为 Gurobi 多趟回仓补货模型：

- 每辆实体车展开成多个 trip。
- 每个 trip 必须从中央仓库出发。
- 每个 trip 必须回到中央仓库。
- 每个 trip 单独受 260kg 载重限制。
- 不能在非仓库地点补货。

Gurobi 最优性：

| 规模 | 状态 | Gap |
| --- | --- | ---: |
| small | OPTIMAL | 5.5593% |
| medium | OPTIMAL | 0.2313% |
| large | OPTIMAL | 2.9344% |

当前 `MIPGap=0.10`，所以这些结果是在 10% 容差内证明的最优解。

## 6. 地图检查

| 规模 | city_size | nodes | edges | stations | one-way | 坐标越界 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | 42 | 22 | 92 | 5 | 2 | 0 |
| medium | 50 | 33 | 189 | 8 | 3 | 0 |
| large | 70 | 53 | 288 | 12 | 6 | 0 |

说明：

- RS 普通充电站插头数正确：small 为 2，medium / large 为 8。
- BSS 换电站没有 `num_slots` 字段是正常的。
- 小地图看起来分散，主要来自随机路网拓扑，不是坐标越界。

## 7. 有用文件说明

| 文件 | 作用 |
| --- | --- |
| `gui_main.py` | 当前总 UI 入口 |
| `大作业物流车队/config.py` | 动态 / MARL 主参数源 |
| `config.py` | 根目录兼容参数 |
| `大作业物流车队/export_integrated_results.py` | 导出动态算法和 MARL 结果 |
| `大作业物流车队/rl_env3.py` | MARL 环境与任务释放节奏 |
| `model_static3/export_gurobi_results.py` | Gurobi 静态结果导出入口 |
| `model_static3/gurobi_promoter.py` | Gurobi 多趟回仓补货模型 |
| `model_static3/task_simulator.py` | Gurobi 静态任务生成器 |
| `models/rl_marl_scheduler_v1_parameter_tuned.zip` | 当前优先使用的 MARL 模型 |
| `resultOutput/dynamic/` | 启发式 / 超启发式结果 |
| `resultOutput/marl/` | MARL 结果 |
| `resultOutput/animation/` | 动态演示 HTML |
| `gurobiOutput/` | Gurobi 结果 |

## 8. 推荐运行顺序

如果只是看现有结果，直接打开 UI：

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
python gui_main.py
```

如果要重新生成所有结果再看 UI：

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
python "大作业物流车队\export_integrated_results.py" --scales small medium large --methods NEAREST MAX_WEIGHT REGRET HYPER_HEURISTIC MARL-PPO --force-maps
python "model_static3\export_gurobi_results.py" --scales small medium large
python gui_main.py
```

注意：Gurobi license 绑定 Windows 用户 `16x`，如果在受限沙箱用户下运行可能会报 `User name mismatch`。你在自己的 CMD / Anaconda Prompt 里跑 `python "model_static3\export_gurobi_results.py"` 是正确方式。

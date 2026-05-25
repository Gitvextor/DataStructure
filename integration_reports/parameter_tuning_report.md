# 参数调优与 Gurobi 回仓补货修正报告

生成时间：2026-05-12

## 1. 本轮边界

本轮没有修改 UI，没有修改 `main0`，没有修改动态启发式 / 超启发式 / MARL 的核心调度逻辑。

本轮主要做了两件事：

- 调整展示参数，让 `small / medium / large` 分别覆盖约 `6h / 12h / 24h`。
- 修正 Gurobi 静态模型的回仓补货口径，让它和动态仿真一样允许车辆回中央仓库重新装货。

统一车辆约束仍然是：

| 规模 | 车辆数 | 电量上限 | 载重上限 | 充电站插头 |
| --- | ---: | ---: | ---: | ---: |
| small | 5 | 80 | 260 | 2 |
| medium | 10 | 80 | 260 | 8 |
| large | 16 | 80 | 260 | 8 |

## 2. 当前任务参数

| 规模 | 动态 / MARL 目标任务数 | 时间窗口 |
| --- | ---: | ---: |
| small | 24 | 360 min |
| medium | 45 | 720 min |
| large | 72 | 1440 min |

关键参数：

| 参数 | 当前值 | 说明 |
| --- | ---: | --- |
| `TASK_DEADLINE_BUFFER` | 255.0 | 约 3~4 小时任务存活期，给远距离与充电排队留弹性 |
| `TASK_GENERATION_RATE` | 0.20 | large 24h 可生成 50+ 任务，且不会把基线压得过分失真 |
| `COOP_TASK_PROBABILITY` | 0.05 | 少量超载任务，用于展示多车协同 |
| `DEFAULT_SPEED` | 48.0 | 车辆速度保持在约 50 km/h 内 |
| `DEFAULT_CHARGING_RATE` | 1.2 | 补能速度保持相对现实，不做夸张加速 |

## 3. 动态算法与 MARL 结果

| 方法 | 规模 | 完成率 | 完成任务 | 失败任务 | Pending | 任务数 | 最后时间 | 最晚生成 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NEAREST | small | 90.00% | 9 | 1 | 0 | 10 | 535 | 315 |
| NEAREST | medium | 75.86% | 22 | 7 | 0 | 29 | 1010 | 705 |
| NEAREST | large | 70.00% | 49 | 21 | 0 | 70 | 1850 | 1430 |
| MAX_WEIGHT | small | 100.00% | 10 | 0 | 0 | 10 | 360 | 315 |
| MAX_WEIGHT | medium | 75.86% | 22 | 7 | 0 | 29 | 1010 | 705 |
| MAX_WEIGHT | large | 67.14% | 47 | 23 | 0 | 70 | 1835 | 1430 |
| REGRET | small | 100.00% | 10 | 0 | 0 | 10 | 360 | 315 |
| REGRET | medium | 75.86% | 22 | 7 | 0 | 29 | 1010 | 705 |
| REGRET | large | 67.14% | 47 | 23 | 0 | 70 | 1835 | 1430 |
| HYPER_HEURISTIC | small | 100.00% | 6 | 0 | 0 | 6 | 385 | 355 |
| HYPER_HEURISTIC | medium | 94.74% | 18 | 1 | 0 | 19 | 715 | 645 |
| HYPER_HEURISTIC | large | 91.89% | 34 | 3 | 0 | 37 | 1650 | 1295 |
| MARL-PPO | small | 100.00% | 24 | 0 | 0 | 24 | 375 | 355 |
| MARL-PPO | medium | 100.00% | 45 | 0 | 0 | 45 | 760 | 715 |
| MARL-PPO | large | 100.00% | 72 | 0 | 0 | 72 | 1480 | 1435 |

说明：

- `NEAREST / MAX_WEIGHT / REGRET` 作为基线对照组，large 保留在约 67%~70%，更容易和进阶算法形成对比。
- `HYPER_HEURISTIC` 三规模均超过 80%。
- `MARL-PPO` 三规模均达到 100%，且 large 已经覆盖 24h，不再是之前的 390min。

## 4. Gurobi 回仓补货修正

原 Gurobi 静态模型的问题：

```text
每辆车最多出仓一次
每辆车整个规划期总任务重量 <= 260kg
```

这和动态仿真的业务规则不一致。正确规则应为：

```text
车辆可以回中央仓库重新装货
每一趟从中央仓库出发时最多装 260kg
只能在中央仓库补货，不能在其他地方虚空装货
```

本轮只修正 Gurobi 静态模型的这部分约束：把每辆实体车展开成多个“趟次槽位”，每个趟次都必须从中央仓库出发并回到中央仓库，每趟单独受 260kg 载重限制。

## 5. Gurobi 最新结果

Gurobi 静态任务数已对齐 MARL：

| 规模 | 静态任务数 | 时间窗口 | Gurobi 状态 | 完成率 | 完成任务 | 失败任务 | Runtime |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| small | 24 | 6h | OPTIMAL | 91.67% | 22 | 2 | 1.01s |
| medium | 45 | 12h | OPTIMAL | 91.11% | 41 | 4 | 4.55s |
| large | 72 | 24h | OPTIMAL | 93.06% | 67 | 5 | 20.18s |

最优性说明：

- small 日志：`Optimal solution found`，gap `5.5593%`。
- medium 日志：`Optimal solution found`，gap `0.2313%`。
- large 日志：`Optimal solution found`，gap `2.9344%`。
- 当前 `MIPGap=0.10`，因此这些结果是在 10% 容差内证明的最优解。

## 6. 地图检查

固定地图数据检查结果：

| 规模 | city_size | nodes | edges | stations | one-way | 坐标越界 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | 42 | 22 | 92 | 5 | 2 | 0 |
| medium | 50 | 33 | 189 | 8 | 3 | 0 |
| large | 70 | 53 | 288 | 12 | 6 | 0 |

补充说明：

- RS 普通充电站插头数正确：small 为 2，medium / large 为 8。
- BSS 换电站没有 `num_slots` 字段是正常的，它使用 `swap_time / swap_cost`。
- 小地图看起来分散，主要是固定地图随机路网拓扑本身导致，不是坐标越界或地图文件损坏。

## 7. 关键文件

| 文件 | 作用 |
| --- | --- |
| `config.py` | 根目录参数，供旧入口保持一致 |
| `大作业物流车队/config.py` | 集成导出 / MARL / 动态仿真的主参数源 |
| `大作业物流车队/rl_env3.py` | MARL 任务按时间进度释放，避免 large 任务集中在前几小时 |
| `model_static3/gurobi_promoter.py` | Gurobi 静态多趟回仓补货模型 |
| `model_static3/export_gurobi_results.py` | Gurobi 静态任务数、求解时间、MIP 参数 |
| `model_static3/task_simulator.py` | Gurobi 静态任务重量口径，与动态任务保持一致 |

## 8. 验证命令

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
python "大作业物流车队\export_integrated_results.py" --scales small medium large --methods NEAREST MAX_WEIGHT REGRET HYPER_HEURISTIC --force-maps
python "大作业物流车队\export_integrated_results.py" --scales small medium large --methods MARL-PPO
python "model_static3\export_gurobi_results.py" --scales small medium large
python gui_main.py
```

# 联调结果说明报告

## 1. 本次联调范围

- 固定地图目录：`lastMap/`
- 动态算法结果目录：`resultOutput/dynamic/`
- MARL 结果目录：`resultOutput/marl/`
- Gurobi 结果目录：`gurobiOutput/`

## 2. 输出目录说明

- 动态算法结果目录：`E:\数据结构作业终版\--main\--main\resultOutput\dynamic`
- MARL 结果目录：`E:\数据结构作业终版\--main\--main\resultOutput\marl`
- Gurobi 结果目录：`E:\数据结构作业终版\--main\--main\gurobiOutput`

## 3. 结果摘要

| 规模 | 方法 | 完成率 | 完成任务数 | 失败任务数 | 总成本 | 运行时间 | 地图 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| small | NEAREST | 50.00 | 10 | 2 | 5537.19 | 0.05s | `map_small_fixed.json` |
| small | MAX_WEIGHT | 50.00 | 10 | 2 | 5537.19 | 0.06s | `map_small_fixed.json` |
| small | REGRET | 50.00 | 10 | 2 | 5537.19 | 0.06s | `map_small_fixed.json` |
| small | META_HEURISTIC | 50.00 | 10 | 2 | 5537.19 | 0.54s | `map_small_fixed.json` |
| small | HYPER_HEURISTIC | 45.00 | 9 | 2 | 6212.60 | 1.81s | `map_small_fixed.json` |
| small | MARL-PPO | 62.50 | 15 | 9 | 5999.91 | 0.67s | `map_small_fixed.json` |
| medium | NEAREST | 52.27 | 23 | 12 | 11729.05 | 0.33s | `map_medium_fixed.json` |
| medium | MAX_WEIGHT | 52.27 | 23 | 12 | 11729.05 | 0.36s | `map_medium_fixed.json` |
| medium | REGRET | 52.27 | 23 | 12 | 11729.05 | 0.36s | `map_medium_fixed.json` |
| medium | META_HEURISTIC | 52.27 | 23 | 12 | 11729.05 | 3.72s | `map_medium_fixed.json` |
| medium | HYPER_HEURISTIC | 50.00 | 22 | 12 | 12531.67 | 7.58s | `map_medium_fixed.json` |
| medium | MARL-PPO | 76.67 | 46 | 14 | 12290.95 | 4.74s | `map_medium_fixed.json` |
| large | NEAREST | 54.05 | 80 | 55 | 47102.56 | 3.05s | `map_large_fixed.json` |
| large | MAX_WEIGHT | 54.05 | 80 | 55 | 46477.42 | 3.78s | `map_large_fixed.json` |
| large | REGRET | 53.38 | 79 | 55 | 47000.06 | 4.02s | `map_large_fixed.json` |
| large | META_HEURISTIC | 55.41 | 82 | 53 | 46219.24 | 26.31s | `map_large_fixed.json` |
| large | HYPER_HEURISTIC | 51.35 | 76 | 59 | 51256.78 | 55.67s | `map_large_fixed.json` |
| large | MARL-PPO | 62.50 | 75 | 45 | 36350.39 | 34.63s | `map_large_fixed.json` |

## 4. 联调说明

- MARL 动态逻辑统一使用 `大作业物流车队/` 下的最新实现与已训练模型。
- 静态 Gurobi 保持 `model_static3/` 原有求解逻辑，只新增统一地图读取与统一结果导出。
- 元启发式与超启发式保持原算法主体不变，只通过桥接层适配到统一动态图、统一地图和统一结果结构。
- 共享 UI 读取 `lastMap/`、`resultOutput/` 和 `gurobiOutput/` 中的结果文件，不再直接侵入各算法内部对象。

## 5. 当前限制

- 当前统一的是固定地图和结果输出格式，动态任务仍由仿真引擎按原逻辑生成。
- 动态仿真总成本与静态 Gurobi 目标值口径不完全一致，展示时应结合字段含义解释。
- 本机当前 Python 环境未就绪 `gurobipy`，因此本轮报告可能缺少实际导出的 Gurobi 结果文件。
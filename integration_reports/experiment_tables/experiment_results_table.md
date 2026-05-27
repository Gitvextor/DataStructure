# 实验结果汇总表

说明：UI 中的 `RL_Agent` 对应本表中的 `MARL-PPO`。CSV 使用 UTF-8 BOM 编码，Excel 可直接打开。

| method | scale | num_vehicles | duration_hour | num_tasks | completed_tasks | failed_tasks | pending_tasks | completion_rate | total_cost | runtime |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NEAREST | small | 5 | 6.0 | 10 | 9 | 1 | 0 | 90.0 | 944.5887 | 0.0367 |
| NEAREST | medium | 10 | 12.0 | 29 | 23 | 6 | 0 | 79.3103 | 4158.5455 | 0.1719 |
| NEAREST | large | 16 | 24.0 | 70 | 49 | 21 | 0 | 70.0 | 14608.8214 | 0.7322 |
| MAX_WEIGHT | small | 5 | 6.0 | 10 | 10 | 0 | 0 | 100.0 | 462.7016 | 0.0382 |
| MAX_WEIGHT | medium | 10 | 12.0 | 29 | 22 | 7 | 0 | 75.8621 | 4564.36 | 0.1942 |
| MAX_WEIGHT | large | 16 | 24.0 | 70 | 47 | 23 | 0 | 67.1429 | 14486.6952 | 0.802 |
| REGRET | small | 5 | 6.0 | 10 | 10 | 0 | 0 | 100.0 | 462.7016 | 0.032 |
| REGRET | medium | 10 | 12.0 | 29 | 22 | 7 | 0 | 75.8621 | 4470.5362 | 0.2457 |
| REGRET | large | 16 | 24.0 | 70 | 46 | 24 | 0 | 65.7143 | 14927.3908 | 1.1934 |
| META_HEURISTIC | small | 5 | 6.0 | 10 | 10 | 0 | 0 | 100.0 | 462.7016 | 0.46 |
| META_HEURISTIC | medium | 10 | 12.0 | 29 | 22 | 7 | 0 | 75.8621 | 4568.7719 | 2.046 |
| META_HEURISTIC | large | 16 | 24.0 | 70 | 50 | 20 | 0 | 71.4286 | 13346.9079 | 8.0569 |
| HYPER_HEURISTIC | small | 5 | 6.0 | 6 | 6 | 0 | 0 | 100.0 | 171.8333 | 0.0875 |
| HYPER_HEURISTIC | medium | 10 | 12.0 | 19 | 17 | 2 | 0 | 89.4737 | 1586.4831 | 3.4004 |
| HYPER_HEURISTIC | large | 16 | 24.0 | 37 | 34 | 3 | 0 | 91.8919 | 3984.5346 | 5.0139 |
| MARL-PPO | small | 5 | 6.0 | 24 | 24 | 0 | 0 | 100.0 | 1423.9916 | 0.5696 |
| MARL-PPO | medium | 10 | 12.0 | 45 | 45 | 0 | 0 | 100.0 | 3270.049 | 3.231 |
| MARL-PPO | large | 16 | 24.0 | 72 | 72 | 0 | 0 | 100.0 | 8119.7267 | 13.854 |
| GUROBI | small | 5 | 6.0 | 24 | 21 | 3 | 0 | 87.5 | 292.107 | 0.6231 |
| GUROBI | medium | 10 | 12.0 | 45 | 41 | 4 | 0 | 91.1111 | 716.0989 | 2.942 |
| GUROBI | large | 16 | 24.0 | 72 | 65 | 7 | 0 | 90.2778 | 1651.1146 | 15.2757 |

## 规模设置

| scale | num_vehicles | battery_capacity | vehicle_capacity | duration_min | duration_hour | configured_num_tasks | station_slots |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| small | 5 | 80.0 | 260.0 | 360 | 6.0 | 24 | 2 |
| medium | 10 | 80.0 | 260.0 | 720 | 12.0 | 45 | 8 |
| large | 16 | 80.0 | 260.0 | 1440 | 24.0 | 72 | 8 |

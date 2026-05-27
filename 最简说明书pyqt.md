把这 5 条当成今天的照抄清单就行。

先进入环境和项目目录：

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
```

先快速生成一个能看的小规模成品：

```powershell
python "大作业物流车队\export_integrated_results.py" --scales small --methods NEAREST META_HEURISTIC HYPER_HEURISTIC MARL-PPO --force-maps
```

打开总 UI：

```powershell
python integration_gui.py
```

如果你想把三种规模都生成出来：

```powershell
python "大作业物流车队\export_integrated_results.py" --scales small medium large --methods NEAREST MAX_WEIGHT REGRET META_HEURISTIC HYPER_HEURISTIC MARL-PPO --force-maps
```

如果你还想看 Gurobi：

```powershell
python "model_static3\export_gurobi_results.py" --scales small medium large
python integration_gui.py
```

在 UI 里最先这样选：

- `展示模式` -> `启发式算法`
- `规模` -> `small`
- `方法` -> `NEAREST`
- 点 `开始仿真`

然后再切：

- `META_HEURISTIC`
- `HYPER_HEURISTIC`
- `MARL -> MARL-PPO`

如果你卡在哪一步，把命令行报错原样发我，我继续接着帮你。

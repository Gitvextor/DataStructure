# 总 UI 运行与打包说明

## 0. 小白版最短操作

如果你现在什么都不想研究，只想先把成品跑起来看效果，那就按下面做。

### 0.1 第一步：打开命令行

推荐你用这两种之一：

1. `Anaconda Prompt`
2. `PowerShell`

如果你完全不知道用哪个，就先打开 `Anaconda Prompt`。

### 0.2 第二步：进入项目目录

把下面两行直接输入进去：

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
```

如果第一行报错，说找不到 `conda`，那说明你不是在 Anaconda Prompt 里。

这时你有两个办法：

1. 关掉当前窗口，重新打开 `Anaconda Prompt`
2. 或者继续用你当前的 Python 环境，但这样不一定最稳

### 0.3 第三步：先生成结果文件

第一次建议你先跑一个小规模测试，快一些：

```powershell
python "大作业物流车队\export_integrated_results.py" --scales small --methods NEAREST META_HEURISTIC HYPER_HEURISTIC MARL-PPO --force-maps
```

这条命令干了什么：

- 生成 `small` 固定地图
- 跑启发式
- 跑元启发式
- 跑超启发式
- 跑已经训练好的 MARL 模型
- 生成地图结果 JSON
- 生成动态小车演示 HTML

你会在命令行里看到很多输出，这都是正常的。

尤其是：

- `[Dynamic] ...`
- `[Hyper] ...`
- `[GA] ...`
- `[PSO] ...`
- `[ACO] ...`

这些都不是报错，是算法运行日志。

### 0.4 第四步：怎么知道这一步跑完了

最简单的判断方式：

- 命令行不再继续刷输出
- 最下面重新出现可输入的提示符

比如重新出现：

```text
(rl_lab) E:\数据结构作业终版\--main\--main>
```

这就表示这条命令已经跑完了。

### 0.5 第五步：启动总 UI

然后直接输入：

```powershell
python integration_gui.py
```

如果一切正常，会弹出一个界面。

### 0.6 第六步：在 UI 里先看什么

第一次最建议你这样点：

1. `展示模式` 选 `启发式算法`
2. `规模` 选 `small`
3. `方法` 选 `NEAREST`
4. 点击按钮 `开始仿真`

注意：

- 这个按钮现在本质上不是“重新训练/重新求解”
- 它现在主要是在“读取已经生成好的结果文件并展示”

点完后你会看到三块内容：

1. 地图和路径
2. 指标对比图
3. 动态演示

### 0.7 第七步：继续看其他成品

然后你可以继续这样切换：

1. `启发式算法 -> META_HEURISTIC -> small`
2. `启发式算法 -> HYPER_HEURISTIC -> small`
3. `MARL -> MARL-PPO -> small`

这样你就能看到：

- 普通启发式
- 元启发式
- 超启发式
- MARL

在同一张 `small` 地图上的展示效果。

### 0.8 第八步：如果你想看完整 small / medium / large

等你先确认 `small` 能打开后，再回到命令行运行：

```powershell
python "大作业物流车队\export_integrated_results.py" --scales small medium large --methods NEAREST MAX_WEIGHT REGRET META_HEURISTIC HYPER_HEURISTIC MARL-PPO --force-maps
```

这次会更久一点，因为它会把三种规模都跑完。

跑完后重新打开：

```powershell
python integration_gui.py
```

然后你就可以在 UI 里切：

- `small`
- `medium`
- `large`

### 0.9 第九步：如果你还想看 Gurobi

在命令行再输入：

```powershell
python "model_static3\export_gurobi_results.py" --scales small medium large
```

如果这一步成功了，你就能在总 UI 里把 `展示模式` 切到：

- `GUROBI`

然后再切：

- `small`
- `medium`
- `large`

如果这一步失败了，而且提示：

```text
No module named 'gurobipy'
```

那不是你操作错了，而是你当前环境还没把 Gurobi 配好。

这时你先看启发式和 MARL 就行。

---

## 1. 这份说明是做什么的

这份说明只回答两件事：

- 你现在怎么把总 UI 跑起来，并逐个查看启发式、MARL、Gurobi 三部分效果
- 你后面如果要自己打包成 `exe`，至少需要带哪些文件

当前总 UI 入口是：

```text
integration_gui.py
```

注意：

- 原来的 [gui_main.py](E:\数据结构作业终版\--main\--main\gui_main.py) 我没有继续大改，保留原风格和原思路
- 现在用于课程展示和三模块联调的是新的总 UI：[integration_gui.py](E:\数据结构作业终版\--main\--main\integration_gui.py)
- MARL 动态逻辑统一按照 `大作业物流车队/` 里的最新实现
- 启发式、元启发式、超启发式、Gurobi 都不改算法主体，只统一地图读取、结果输出和 UI 读取接口

---

## 2. 推荐运行环境

推荐优先在你说的 `rl_lab` 环境里运行。

如果你本机有 Conda，建议先执行：

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
```

如果你暂时不用 `rl_lab`，也至少要保证当前 Python 环境里有这些依赖：

- `stable_baselines3`
- `PyQt5`
- `matplotlib`
- `networkx`
- `numpy`

如果你想在总 UI 里内嵌播放“会动的小车动画”，还需要：

- `PyQtWebEngine`

如果没装 `PyQtWebEngine`，总 UI 仍然可以启动；只是“动态演示”页会给你一个本地 HTML 链接，点开后在默认浏览器里播放动画。

---

## 3. 现在这套总 UI 读哪些目录

总 UI 只读文件，不现场重写算法。

它依赖下面这些目录：

```text
lastMap/
resultOutput/dynamic/
resultOutput/marl/
gurobiOutput/
resultOutput/animation/
```

含义分别是：

- `lastMap/`：三张固定地图
- `resultOutput/dynamic/`：启发式、元启发式、超启发式结果
- `resultOutput/marl/`：MARL 结果
- `gurobiOutput/`：Gurobi 离线求解结果
- `resultOutput/animation/`：动态演示 HTML

---

## 4. 固定地图文件

这次联调统一使用下面三张地图：

```text
lastMap/
├── map_small_fixed.json
├── map_medium_fixed.json
└── map_large_fixed.json
```

三类方法都应读取这一套地图：

- 启发式 / 元启发式 / 超启发式
- MARL
- Gurobi

---

## 5. 先导出结果，再开 UI

### 5.1 导出启发式、元启发式、超启发式、MARL

先运行：

```powershell
python "大作业物流车队\export_integrated_results.py" --scales small medium large --methods NEAREST MAX_WEIGHT REGRET META_HEURISTIC HYPER_HEURISTIC MARL-PPO --force-maps
```

这条命令会做这些事：

- 重新生成并保存三张固定地图到 `lastMap/`
- 跑 `NEAREST / MAX_WEIGHT / REGRET`
- 跑元启发式 `META_HEURISTIC`
- 跑超启发式 `HYPER_HEURISTIC`
- 读取已经训练好的 MARL 模型并推理
- 输出统一 JSON 到 `resultOutput/`
- 输出动态演示 HTML 到 `resultOutput/animation/`

MARL 使用的现成模型是：

```text
大作业物流车队\models\best\rl_marl_scheduler_v1_best_recommended.zip
```

不需要重新训练。

### 5.2 如果你要看 Gurobi，再单独导出

再运行：

```powershell
python "model_static3\export_gurobi_results.py" --scales small medium large
```

正常情况下会生成：

```text
gurobiOutput/
├── gurobi_small_result.json
├── gurobi_medium_result.json
└── gurobi_large_result.json
```

如果这里报：

```text
ModuleNotFoundError: No module named 'gurobipy'
```

说明当前环境还没有把 Gurobi Python 侧配好。这不是 UI 的问题，是求解环境没就绪。

---

## 6. 启动总 UI

导出完成后，运行：

```powershell
python integration_gui.py
```

---

## 7. 总 UI 里怎么查看

### 7.1 模式切换

总 UI 里现在有三种模式：

- `启发式算法`
- `MARL`
- `GUROBI`

### 7.2 规模切换

每种模式下都可以切：

- `small`
- `medium`
- `large`

对应读取：

- `lastMap/map_small_fixed.json`
- `lastMap/map_medium_fixed.json`
- `lastMap/map_large_fixed.json`

### 7.3 方法切换

在 `启发式算法` 模式下，可以看：

- `NEAREST`
- `MAX_WEIGHT`
- `REGRET`
- `META_HEURISTIC`
- `HYPER_HEURISTIC`

在 `MARL` 模式下，看：

- `MARL-PPO`

在 `GUROBI` 模式下，看：

- `GUROBI`

### 7.4 三个标签页分别看什么

总 UI 里主要看三块：

- 地图与路径展示
- 结果对比看板
- 动态演示

其中“动态演示”对你最重要：

- 启发式、元启发式、超启发式、MARL 会读取对应的 HTML 动画
- 这部分保留了“渐变底图 + 小车运动”的展示路线
- 如果你的环境有 `PyQtWebEngine`，会直接在 UI 里播放
- 如果没有 `PyQtWebEngine`，会在这个标签页里给出本地 HTML 链接，点开后在浏览器里看动画

Gurobi 是静态优化结果，所以它主要看路径图和指标对比，不强调动态小车演示。

---

## 8. 结果文件现在在哪里

### 8.1 启发式 / 元启发式 / 超启发式

```text
resultOutput/dynamic/
```

里面会有例如：

```text
nearest_small_result.json
max_weight_medium_result.json
regret_large_result.json
meta_heuristic_small_result.json
hyper_heuristic_large_result.json
```

### 8.2 MARL

```text
resultOutput/marl/
```

里面会有：

```text
marl_small_result.json
marl_medium_result.json
marl_large_result.json
```

### 8.3 动态演示 HTML

```text
resultOutput/animation/
```

里面会有例如：

```text
nearest_small_dynamic.html
meta_heuristic_medium_dynamic.html
hyper_heuristic_large_dynamic.html
marl_ppo_small_dynamic.html
```

### 8.4 Gurobi

```text
gurobiOutput/
```

里面会有：

```text
gurobi_small_result.json
gurobi_medium_result.json
gurobi_large_result.json
```

---

## 9. 你第一次建议怎么试

建议按这个顺序来：

1. 先运行动态/MARL 统一导出脚本
2. 再运行 `python integration_gui.py`
3. 先在 UI 里选 `启发式算法 -> NEAREST -> small`
4. 再看 `META_HEURISTIC -> small`
5. 再看 `HYPER_HEURISTIC -> small`
6. 再切到 `MARL -> small`
7. 最后再切 `medium / large`
8. 如果你已经导出了 `gurobiOutput/`，再切 `GUROBI`

这样最容易一眼看出：

- 同一张地图下不同方法的路径差异
- 动态方法和 MARL 的完成率、成本差异
- Gurobi 静态规划和动态方法的展示差异

---

## 10. 如果 UI 报错，优先检查什么

### 10.1 提示找不到结果文件

先检查你是不是还没导出：

- `resultOutput/dynamic/*.json`
- `resultOutput/marl/*.json`
- `gurobiOutput/*.json`

### 10.2 GUROBI 模式打不开

通常只有两种原因：

- 你还没运行 `model_static3/export_gurobi_results.py`
- 当前环境没有 `gurobipy` 或许可证没配好

### 10.3 动态演示页打不开

先检查：

- `resultOutput/animation/` 里有没有对应 `*.html`

如果 HTML 已经有，但 UI 内嵌不播放，通常是：

- 没装 `PyQtWebEngine`

这种情况不影响总 UI 启动，只是改成浏览器外部打开。

---

## 11. UI 如何自检项目是否跑通

你可以按下面这个最小自检流程确认项目已经跑通：

1. 运行统一导出脚本后，确认 `lastMap/` 下已经有三张固定地图
2. 确认 `resultOutput/dynamic/` 下已经有 `nearest_* / max_weight_* / regret_* / meta_heuristic_* / hyper_heuristic_*`
3. 确认 `resultOutput/marl/` 下已经有 `marl_small_result.json`、`marl_medium_result.json`、`marl_large_result.json`
4. 确认 `resultOutput/animation/` 下已经有对应的 `*_dynamic.html`
5. 打开 `python integration_gui.py`
6. 在 UI 里依次测试：
   - `启发式算法 -> NEAREST -> small`
   - `启发式算法 -> META_HEURISTIC -> medium`
   - `启发式算法 -> HYPER_HEURISTIC -> large`
   - `MARL -> MARL-PPO -> small`
7. 每次点击后，至少应看到三件事：
   - 地图页有底图和车辆路径
   - 对比看板页有指标柱状图/雷达图
   - 动态演示页能播放，或者给出本地 HTML 链接

如果你已经导出了 `gurobiOutput/`，再追加检查：

1. `GUROBI -> small`
2. `GUROBI -> medium`
3. `GUROBI -> large`

正常现象是：

- Gurobi 有地图和指标对比
- Gurobi 不一定有动态小车动画
- 日志区能看到当前读取的 `map_path`、完成率、总成本、失败任务数和运行时间

---

## 12. 一键联调命令

如果你想一次性刷新整套结果，可以运行：

```powershell
python integration_pipeline.py --skip-gurobi
```

如果你的环境已经装好了 `gurobipy`，也可以直接：

```powershell
python integration_pipeline.py
```

它会：

- 刷新固定地图
- 刷新启发式 / 元启发式 / 超启发式 / MARL 结果
- 尝试导出 Gurobi 结果
- 生成联调说明报告

联调报告位置：

[integration_reports/integration_summary.md](E:\数据结构作业终版\--main\--main\integration_reports\integration_summary.md)

---

## 13. 自己打包 exe 时至少要带哪些文件

如果你只是要“看结果展示”，最少要带：

```text
integration_gui.py
ui_main.py
integration_common.py
integration_result_viewer.py
visualization/dynamic_visualizer.py
lastMap/
resultOutput/
gurobiOutput/
```

如果你还想让打包后的程序具备“重新导出结果”的能力，还要再带：

```text
大作业物流车队/
model_static3/
models/
```

其中尤其不能少的是：

- `大作业物流车队/models/best/rl_marl_scheduler_v1_best_recommended.zip`

### 13.1 推荐打包方式

推荐用 `PyInstaller`，并优先选择 `--onedir` 方式。

原因很简单：

- 这个项目不是只有一个脚本，还依赖地图、结果 JSON、动画 HTML、模型文件
- `--onedir` 对这类“程序 + 数据目录”的展示项目更稳
- 出现路径问题时也更容易排查

如果你当前环境还没装，可以先装：

```powershell
pip install pyinstaller
```

然后在项目根目录运行一个最基础的打包命令：

```powershell
pyinstaller --noconfirm --onedir --windowed ^
  --name FleetIntegratedUI ^
  --add-data "lastMap;lastMap" ^
  --add-data "resultOutput;resultOutput" ^
  --add-data "gurobiOutput;gurobiOutput" ^
  integration_gui.py
```

如果你希望打包后的程序里也保留重新导出结果的能力，可以把这些目录也一起带上：

```powershell
pyinstaller --noconfirm --onedir --windowed ^
  --name FleetIntegratedUI ^
  --add-data "lastMap;lastMap" ^
  --add-data "resultOutput;resultOutput" ^
  --add-data "gurobiOutput;gurobiOutput" ^
  --add-data "大作业物流车队;大作业物流车队" ^
  --add-data "model_static3;model_static3" ^
  --add-data "models;models" ^
  integration_gui.py
```

### 13.2 打包后的检查点

打包完成后，至少检查这几件事：

1. `dist/FleetIntegratedUI.exe` 能启动
2. 能正常打开 `启发式算法 -> NEAREST -> small`
3. 能正常打开 `MARL -> MARL-PPO -> medium`
4. 如果已经带了 `gurobiOutput/`，能打开 `GUROBI -> large`
5. 动态演示页能内嵌播放，或者能跳转本地 HTML

---

## 14. 一句话使用方式

先导出统一结果，再开 `integration_gui.py`。

你在总 UI 里按“模式 + 规模 + 方法”切换，就能分别查看：

- 启发式 / 元启发式 / 超启发式
- MARL
- Gurobi

并且动态方法会尽量保留原来那种“渐变底图上小车跑动”的展示效果。

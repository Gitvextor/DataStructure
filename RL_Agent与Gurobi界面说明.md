# RL_Agent 与 Gurobi 界面说明

这份说明只解释两件事：

1. `RL_Agent` 现在如何接入和其他策略相同的动态仿真动画
2. `Gurobi` 为什么不做小车动画，而是单独展示求解结果页

---

## 1. RL_Agent 现在已经接入动态动画

当前 `main` 里的界面仍然沿用 `main0` 的主流程。

其中：

- 传统动态策略：仍然走现场仿真 + 原版动画生成链路
- `RL_Agent`：在共享 UI 中桥接为读取已导出的 `MARL-PPO` 结果和对应动画 HTML

这样处理的原因是：

- 你指定的新 MARL 模型本来就更适合三种固定规模
- 共享 UI 里如果强行把它改成和启发式一样的“任意参数现场推理”，反而更容易和训练分布不一致
- 直接读取 `MARL-PPO` 导出结果，可以稳稳保留动画展示效果

在界面里选择 `RL_Agent` 时，当前实际读取的是：

- 结果文件：`resultOutput/marl/marl_<scale>_result.json`
- 动画文件：`resultOutput/animation/marl_ppo_<scale>_dynamic.html`

也就是说，界面名称仍然保留 `RL_Agent`，但它展示的是你们现在这套固定规模 MARL 成果。

---

传统动态策略仍然是：

1. 在界面里选择策略和规模
2. 点击“开始仿真”
3. `SimulationEngine.run(strategy=...)` 运行对应策略
4. 生成主地图和右侧指标图
5. 调用 `DynamicCityVisualizer`
6. 在“动态推演动画”页签中显示实时动画

也就是说，现在下面这些策略都走同一条动画链路：

- `NEAREST`
- `MAX_WEIGHT`
- `REGRET`
- `RL_Agent`
- `Meta_Heuristic`
- `Hyper_Heuristic`

所以 `RL_Agent` 不再是“只有结果没有动画”，而是和其他动态调度策略一样，可以进入动画页签。

---

## 2. RL_Agent / MARL 使用的模型

`RL_Agent` 现在优先加载这份模型：

`大作业物流车队\models\rl_marl_scheduler_v1_best_recommended.zip`

对应代码位置：

- [algorithms/rl_agent.py](E:/数据结构作业终版/--main/--main/algorithms/rl_agent.py:1)

如果这份模型不存在，程序才会回退到旧模型路径。

---

## 3. 为什么 RL_Agent 看起来更适合三种固定规模

这不是界面问题，而是强化学习模型本身的特点。

`RL_Agent / MARL` 是训练好的策略模型，它对训练时的环境分布更敏感，尤其会受这些因素影响：

- 地图规模 `small / medium / large`
- 车辆数量
- 电池上限
- 载重上限
- 任务数量和生成分布

因此：

- 启发式、元启发式、超启发式通常更适合随手改参数再试
- `RL_Agent` 虽然也能运行，但如果参数偏离训练配置太多，表现可能明显波动

### 推荐理解方式

`RL_Agent` 更适合作为“三种标准规模下的训练策略展示”：

- `small`
- `medium`
- `large`

界面上的车辆数、电量、载重仍然可以改，但更建议把它们理解成：

- 对启发式算法：实验参数
- 对 `RL_Agent / MARL`：偏离训练分布的测试参数

如果想看最稳定、最像训练结果的表现，建议优先按对应规模的默认参数运行。

### `大作业物流车队` 里的 MARL 默认参数

下面这组参数来自：

- [大作业物流车队/config.py](E:/数据结构作业终版/--main/--main/大作业物流车队/config.py:1)

推荐你在看 `RL_Agent / MARL` 时，优先按这组参数理解和填写：

#### 通用默认值

- 默认最大电量：`80`
- 默认最大载重：`260`
- 默认速度：`42`

#### 三种规模

- `small`：车辆数 `5`，站点数 `5`，任务数 `24`，时长 `240`
- `medium`：车辆数 `10`，站点数 `8`，任务数 `60`，时长 `480`
- `large`：车辆数 `16`，站点数 `12`，任务数 `120`，时长 `1440`

如果你只是想稳定演示 `RL_Agent`，最推荐这样填：

- `small`：车辆数 `5`，电量 `80`，载重 `260`
- `medium`：车辆数 `10`，电量 `80`，载重 `260`
- `large`：车辆数 `16`，电量 `80`，载重 `260`

---

## 4. Gurobi 为什么不做小车动画

`Gurobi` 本质上是静态优化求解结果，不是逐时刻在线调度器。

所以它更适合展示的是：

- 最终路径
- 目标值
- 完成率
- 路网繁忙路段
- 单行线信息
- 充电站 / 换电站基础信息

而不是像动态调度那样，逐帧播放“小车实时派单和移动”的动画。

因此现在界面对 `Gurobi` 的处理是：

- 左侧：静态路径图
- 右侧：指标分析图
- 额外页签：`GUROBI结果页`

这个结果页会展示：

- 求解状态
- 目标值
- 完成率
- 路网说明
- 单行线信息
- 充电站 / 换电站信息
- 车辆求解路径列表

---

## 5. 推荐运行方式

### 动态策略动画

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
python integration_gui.py
```

在界面里可以切换：

- `NEAREST`
- `MAX_WEIGHT`
- `REGRET`
- `RL_Agent`
- `Meta_Heuristic`
- `Hyper_Heuristic`

### Gurobi 结果页

先导出结果：

```powershell
conda activate rl_lab
cd /d E:\数据结构作业终版\--main\--main
python "model_static3\export_gurobi_results.py" --scales small medium large
```

如果这里报：

```text
No module named 'gurobipy'
```

说明当前 `rl_lab` 环境还没有可用的 Gurobi Python 依赖或授权。
这时不是界面坏了，而是 `GUROBI` 模块本身还不能在这个环境里运行。
你仍然可以正常演示：

- `NEAREST`
- `MAX_WEIGHT`
- `REGRET`
- `RL_Agent`
- `Meta_Heuristic`
- `Hyper_Heuristic`

再打开界面：

```powershell
python integration_gui.py
```

然后在策略里切到：

`GUROBI`

---

## 6. 当前界面层面的原则

这次界面的处理原则是：

- 尽量保持 `main0` 原版布局和动画链路
- 不重写 `main0` 的动态动画逻辑
- 只在 `main` 里做最小桥接
- `RL_Agent` 接入原动画链路
- `Gurobi` 不强行伪造成动态动画，而是单独展示结果页

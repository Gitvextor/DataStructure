# 固定地图模块说明

## 1. 模块目标

本模块只负责统一项目的地图输入，不负责修改算法逻辑。

核心目标：

- 生成并保存三张固定地图
- 所有算法统一按规模读取对应地图
- UI 展示也读取同一张地图

## 2. 固定地图目录

项目根目录下新增：

```text
lastMap/
```

该目录用于保存最终联调用的固定地图文件。

## 3. 地图文件清单

固定地图必须包含三份：

```text
lastMap/
├── map_small_fixed.json
├── map_medium_fixed.json
└── map_large_fixed.json
```

## 4. 规模与地图的绑定关系

后续所有模块统一按下表读取：

| 规模 | 地图文件 |
| --- | --- |
| `small` | `lastMap/map_small_fixed.json` |
| `medium` | `lastMap/map_medium_fixed.json` |
| `large` | `lastMap/map_large_fixed.json` |

## 5. 地图使用原则

这三张固定地图一旦确定，后续展示和对比都应视为标准输入。

要求如下：

- 启发式算法必须读取这里的地图
- MARL 推理必须读取这里的地图
- 静态 Gurobi 求解必须读取这里的地图
- UI 也必须读取这里的地图做可视化

不允许继续使用“运行时随机生成但不落盘”的方式作为最终展示输入。

## 6. 地图内容要求

固定地图应至少能表达以下静态底图信息：

- 仓库节点
- 道路节点
- 充电站 / 换电站节点
- 节点坐标
- 边连接关系
- 边距离
- 边通行时间
- 单行线信息
- 站点类型与站点属性

说明：

- 固定地图保存的是静态路网和站点底图
- 动态任务不要求写入地图文件
- 如需完全可复现实验，任务实例应另行固定

## 7. 与现有代码的关系

当前仓库中已经存在若干地图相关文件和生成逻辑，可作为参考来源：

- `大作业物流车队/models/newmap_small_testmap.json`
- `大作业物流车队/models/newmap_medium_testmap.json`
- `大作业物流车队/models/map_config.json`
- `大作业物流车队/generate_map.py`
- `大作业物流车队/models/graph.py`
- `simulation/engine.py`
- `models/graph.py`
- `model_static3/graph_addchargemodel.py`

本次不是保留多套地图入口，而是要把最终展示统一收口到 `lastMap/`。

## 8. 模块接口要求

后续各模块不应自行猜测地图路径，而应统一按“规模 -> 固定地图路径”的规则读取。

建议在联调层面形成统一约定：

- 输入：`scale`
- 输出：对应固定地图 `map_path`

例如：

- `small -> lastMap/map_small_fixed.json`
- `medium -> lastMap/map_medium_fixed.json`
- `large -> lastMap/map_large_fixed.json`

## 9. 验收标准

固定地图模块完成后，应满足以下条件：

- `lastMap/` 目录存在
- 三张固定地图文件存在
- 三张地图文件命名统一
- 不同算法都能明确映射到同一套地图
- UI 可以按规模切换并定位到对应地图文件

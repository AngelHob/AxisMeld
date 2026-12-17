# Studio · 2026-12-17 生产试用

Windows x64，基于 Blender 5.4 Alpha。该分支用于在工程副本上试用。程序不改系统的 Blender 文件关联。

## 按工作流验收

| 入口 | 本机实测与限制 |
| --- | --- |
| [渲染器](../development/2026-12-17-render-engine-menu.md) | 五个菜单集共享原位置。中英文窗口切换 EEVEE、Cycles、工作台与临时注册的引擎，核对标题、F6、设置和灯光操作。未验证第三方引擎出图。 |
| [API 搜索](../development/2026-12-17-operator-api-search.md) | 窗口回放 20 项，包含按标识执行网格细分、撤销、语言切换、不可用操作、原生键位。搜索框不执行脚本文本。 |
| [帮助与反馈](../development/2026-12-17-help-feedback.md) | 中英文菜单、确认和取消通过。以替身接收打开窗口请求，未测试真实账号粘图、上传与发布。 |
| [后台撤销](../development/2026-12-17-background-undo-hud.md) | 同一最小脚本对照官方 Blender 5.3.0、Tide07 和本批程序，前两者显式要求撤销时崩溃。修复后分进程及连续切换参数均正常退出。 |
| [多切割](../development/2026-12-17-knife-edge-snap.md) | 旧版 8 项中 5 项边定位不准。新版 15 项逐点操作和单步撤销通过，涵盖编辑中非活动物体、密集边、前后层与修饰键。斜面透视约 0.536 像素，其余用例测得 0。另有 20 项悬停像素检查，包括同顶点数的边移动、视图缩放、跨区和 Q 退出。 |
| [右键回划](../development/2026-12-17-hotbox-list-return.md) | 旧版可复现 UV 后无法回物体模式。窗口实测 UV 转物体模式、列表转其他方向、法线转多切割、松键外延、禁用区、中心取消及 Esc。 |
| [空间与命中](../development/2026-12-17-hotbox-footprint.md) | 在 1680×969 的同一截屏区域，组件环可见主体由约 150 像素降到 132，中心从 y≈350 改到 y≈451，更接近鼠标。长列表显示到 y≈955，保留全部行。同一窗口范围内复核四角与窄视口。四视图和单视图内侧净距均为 95、127、95 像素。 |
| [工具架](../development/2026-12-17-shelf-separator.md) | 1920×1009 窗口中英文测试，三根相邻分隔线逐个移除、取消、还原。另测只读、旧配置、跨进程重开。 |
| [剪辑](../development/2026-12-16-sequencer-workspace.md) | 实际重建时，预览单区曾只有 1 像素。修复后恢复到 686 像素。Tide07 副本中主窗、浮窗、隐藏页签、双区预览 238 像素和旧格式恢复均通过。三图一音轨及时刻保持不变。 |
| [动画与渲染设置](../development/2026-12-16-animation-render-menus.md) | 英文和简体中文、活动键控集、平移旋转缩放、播放停止、属性编辑器复用和固定面板。S 保持既有固定变换行为，Shift+S 遵循活动键控集。 |
| [Maya 交换](../development/2026-12-17-maya-exchange-timing-and-images.md) | 本机 Maya 2026.2 和隔离的后台程序检查 MA、MB、FBX。30/1.001 fps 的第 301 帧恢复在 301，既有工程曲线保留。另测分号、美元和百分号路径及故意缺图的告警。 |

## 制作样例与长测基线

[Tide07 制作工程生成器](../../tools/axismeld/examples/tide07)使用自制资产，无需商业工程。原始验证对应 [Tide07 源码](https://github.com/AngelHob/AxisMeld/commit/a013e352e41a5b708177739596c72d91c886a3ce)。机体 170 个封闭网格、29,066 个基础多边形、七骨骼、三机位、几何节点、合成、剪辑、立体声音轨及 144 帧 720p 成片。Studio 又在中文路径解压副本上复测了结构、关联库、动画和粒子。

- Tide07 交换验证覆盖 7 条路径逐帧比较，最大顶点偏差 0.001965 毫米。交换副本使用便于跨软件复现的材质，不代表 Maya 与 Blender 着色完全一致。真实插件版本、注册、停用与重开步骤见[扩展验证](../development/2026-12-16-tide07-plugins.md)。
- Tide07 单进程 3,602.112 秒，2,877 轮，共 10,069 次工具交接、20,138 次撤销、10,069 次重做、2,877 次取消及 14 次副本重开。交接 p95 40.57 毫秒，早晚两段私有内存中位数约增加 19.95 MiB。该次不是 Studio 二进制的一小时数据，也不能排除长期内存增长。
- [此前主机中断记录](2026-12-16-endurance-risk.md)仍然有效。没有证据把系统超时归因到特定应用。图形测试顺序执行。未在额外设备、混合缩放物理多屏、实体数位笔和团队生产插件组合上签收。不要自动修改 PR-07、PR-08 和 PR-10 的人工验收状态。

## 复跑

从仓库根目录运行。每个输出目录须是新路径，完整工程使用副本。窗口脚本在 Windows 上用隔离桌面和独立配置，逐项执行，检查通过标志与进程退出码。

```powershell
python -B tools/axismeld/quickcheck.py
python -B tests/python/axismeld_knife_edge_events.py --blender $exe --output "$out/knife" --preview
python -B tests/python/axismeld_bar_controls_events.py --blender $exe --output "$out/bar"
python -B tests/python/axismeld_sequencer_events.py --blender $exe --output "$out/edit" --project $tide
python -B tests/python/axismeld_animation_render_events.py --blender $exe --output "$out/animation"
python -B tests/python/axismeld_render_engine_events.py --blender $exe --output "$out/engines"
python -B tests/python/axismeld_api_search_events.py --blender $exe --output "$out/search"
python -B tests/python/axismeld_help_feedback_events.py --blender $exe --output "$out/help"
python -B tests/python/axismeld_maya_fps_images.py --blender $exe --mayapy $mayapy --output "$out/exchange"
```

参见[固定目录升级与卸载](../development/2026-12-17-windows-upgrade.md)。手工升级保留原安装的个人配置。静默测试仅用于隔离账户或专用测试键。原版 Blender、便携 ZIP 和历史预览目录保持独立。

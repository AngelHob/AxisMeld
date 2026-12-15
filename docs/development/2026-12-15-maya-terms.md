# Maya 2026.2 简体中文术语

2026-12-15。按[工具切换设计](2026-12-15-tool-switch.md)统一 Maya 菜单、工具环和说明。原有英文源文、命令 ID、选项格与可用状态保持不变。

## 取词依据

本机 Maya 2026.2，maya.exe 产品版本 26.2.0.2567。用安装目录下 resources/MayaStrings 的英文条目与 resources/l10n/zh_CN/MayaStrings 的同名资源键核对。下表为中文文件行号，中文文件 SHA-256 为 `6A34D11FE7FA54C44AA316D5FB34811D4BFEED1D037E42075C5943667248EE4B`。仅核对界面用词，不收录安装文件或 MEL 实现。

| 入口 | 简体中文 | 资源和行号 |
|---|---|---|
| Mesh Tools → Multi-Cut / Quad Draw | 多切割、四边形绘制 | defaultRunTimeCommands 17464、17467。菜单连接见 scripts/startup/PolygonsBuildToolsMenu.mel 118、164 和 defaultRunTimeCommands.mel 9308、9261 |
| 对象 / 顶点 / 边 / 面菜单 | 多切割、四边形绘制工具 | contextPolyTools 对应 11256、11364、11139、11193 和 11254。创建菜单见 11065 |
| 工具选项 | 多切割工具选项、四边形绘制工具选项 | PolygonsBuildToolsMenu 5951、5952。保留独立的齿轮入口 |
| Q、W、E、R | 选择工具、移动工具、旋转工具、缩放工具 | HtoolStrings 62739、62750、62730、62734。移动选项、旋转选项、缩放选项见 40792、37208、37329 |
| 选择 | 套索、绘制选择、框选、拖选、清除选择、基于摄影机的选择、对象模式、取消选择全部 | selectMarkingMenuImpl 37717–37724，dagMenuProc 14724、14668 |
| 轴和捕捉 | 世界、对象、组件、轴、法线、父对象、离散移动、离散旋转、捕捉、捕捉缩放 | translateMarkingMenuImpl 40780–40819，rotateMarkingMenuImpl 37199–37214，scaleMarkingMenuImpl 37312–37334 |
| 工具伴随列表 | 使用 Shift 键进行挤出、使用 Shift 键进行复制、保持 UV、保留子对象、调整模式 | scaleMarkingMenuImpl 37331–37332，translateMarkingMenuImpl 40799、40801、40815 |
| 网格与编辑网格 | 结合、合并、平均化顶点、倒角边、附加到多边形、添加分段、使枢轴居中 | contextPolyTools 11239、11344、11107，defaultRunTimeCommands 18364、14951、19514、15221 |
| 网格工具和法线 | 在网格上投影曲线、重新划分网格、重新拓扑、锁定法线、解除锁定法线 | contextPolyToolsObjectMM 11266，defaultRunTimeCommands 18634、18816、17439、20048 |
| 创建多边形 | 圆锥体、圆柱体、柏拉图多面体、球体、球形谐波、圆环 | contextPolyToolsDefaultMM 11068、11072、11079、11088、11090、11092 |
| 映射和投影 | 基于摄影机的贴图、圆柱形映射、基于法线的贴图、使用投影的曲线分割网格 | contextPolyToolsMM 11223、11224、11227，contextPolyToolsObjectMM 11282 |

## 显示边界和验证

- 工具上下文 32 项、菜单上下文 69 项。100 项可在上述安装资源中逐项核对英文和简中；伴随列表的内部标题 Snap Menu 采用轴向工具中的“捕捉”加上与其他标题一致的“菜单”。
- Blender 的原生 MO 在相同上下文中优先于 Python 注册词库。Maya 专有菜单用独立上下文，工具环另用工具上下文，避免把 Parent 的坐标含义套用到建立父子关系操作。无专属译文时回退到原有界面或操作符译文。世界坐标继续沿用 View3D 上下文。原生菜单、数据名和插件注册项保持原样。
- 原生热盒的标签绘制与测宽共用同一个函数。Python 菜单也用一致的文本上下文。多切割的专有名称和说明同步调整，仍明确说明 Blender 原生算法与 Maya 的差异。
- 单测覆盖专属词与默认上下文隔离。安装版核验中英文切换、界面与提示开关、重载和对象名保护。真实窗口检查工具环、伴随列表、建模菜单的中文文字和可用空间，并核对切回英文后的显示。

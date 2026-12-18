# Ctrl＋右键 · 循环边和环形边工具

Maya 2026 的 polyConvertMM.mel 在东南、西南子环分别放置循环边删除、循环边复制和环形边分割、塌陷。对应 PolyConvertToLoopAndDelete、PolyConvertToLoopAndDuplicate、PolyConvertToRingAndSplit 和 PolyConvertToRingAndCollapse。复制的含义见 [Autodesk 对偏移循环边的说明](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-3A3CBF32-C87F-464A-80C9-7CCC1522D4D5)。保留中间的循环边，两侧各在相邻四边面带的中点加一条新线。分割沿单条环形边带取中点。

复用 Blender 编辑网格的 BMW_EDGELOOP、BMW_EDGERING、dissolve_edges、BM_mesh_esubdivide 和 collapse，放在一个带撤销的编辑器操作中。不得用不相连的重复边替代拓扑内插，不做删除面或拆散顶点。四项沿用热盒现有命令分派与快捷键来源。保留 Blender 原生入口和原本的纯转换命令。

- 局限到可写的单用户静态编辑网格、纯边模式和一条规则四边面带。拒绝隐藏元素、隔离、多对象编辑、形态键、链接覆盖、镜像编辑，以及跨带混选、非流形、端点或分叉不明的路径。环形边分割不在多条路径间任取一条。
- 只在明确可操作时备份整个编辑网格并更改选择。删除使用溶解边并合并共线段所在的顶点，塌陷使用 Blender 自带 UV 插值。分割和复制的选择反馈沿用环切。拒绝整体塌掉网格，操作失败或意外拓扑结果恢复备份。
- 不写新的持久属性，不修改 Blender 内核、UV 模块和现有修改器。按用户安排开发后分别验证开放/闭合面带、边界、撤销、原属性传递、拒绝路径和中文标记菜单。

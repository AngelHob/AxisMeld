# R723 选择修剪副本边界

Maya 2026 的 startup/buildSelectComponentMM.mel 在 Lines 北位控制 selectType -surfaceEdge，与多边形边和等参线各自独立。Blender 的 DNA_curve_types.h 中 Nurb、EditNurb 只保留控制点、阶数、节点矢量等样条数据，曲面没有可拾取的修剪边实体。曲线拆分和独立曲面曲线也不提供这一关系。原生 NURBS 修剪边遮罩继续不支持。

现有 surface_trim._tessellate 在同一份完整三角网格保留轮廓两侧，并由 CDT 的区域来源建立布尔面遮罩。surface_trim._create 在独立副本上加受管删面节点，编辑态刻意不执行删面。因此在副本的编辑网格里，共享两个面且两侧遮罩不同的边就是**当前受管区域分界**。不根据空间形状、原始边序、名称或开边猜测。修改遮罩后只承认当前完整分界，不能追溯最初曲面。

- 北位显示“选择修剪副本边界”。单次替换边选择，保持当前编辑模式和选择域，不增加持久过滤。要求主 Maya 视图、单个本地独享网格、边选择模式、无独显和隐藏，修改器开启且图结构符合 subdiv_hole.delete_mask_name 对 AxisMeld.Trim. 的校验。
- 仅执行时遍历 BMesh。拒绝失效属性、非三角网格、非流形、遮罩分界触及外沿、分叉、断裂及多个环。没有有效边界不清选。操作只更新边选择、选择历史与原生关联选择，使用一次 UNDO。不写几何、遮罩或修改器。
- [NURBS-Python](https://github.com/orbingol/NURBS-Python/blob/5.x/docs/file_formats.rst)（MIT）能表达独立的二维参数修剪曲线，但无法为本机 Blender 现有曲面恢复不存在的修剪域。[rhino-to-blender](https://github.com/exhenrye/rhino-to-blender) 依赖 rhino3dm，修剪面走离散网格，也没有 Blender 原生修剪边拾取域。这里直接使用本项目已有遮罩与 Blender BMesh，不引入这些依赖。

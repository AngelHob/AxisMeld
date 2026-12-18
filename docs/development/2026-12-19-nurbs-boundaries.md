# 四边界成面 · 2026-12-19

## 工作流

本机 Maya 2026 的 defaultRunTimeCommands.mel 第 8419 行调 boundaryToolScript 4。performBoundary.mel 第 492 行说明三边或四边构面。接入四边、两侧直线、输出独立 NURBS 曲面的范围。物体模式选中四条静态可见的单样条开放曲线，活动边作为 U 的第一排，同侧的两条连接边必须是两点直线。对边方向完全由两条连接边确定，必要时只反转读出的点和权重序列。无自动焊接、端点容差吸附或按对象名称猜测。新曲面独立选中，保留四条原件全部数据，不继承来源、动画或材质。

- 两排轮廓允许有多个线段的 Poly 或端点夹持 NURBS。Poly 按单位权重、一次样条表达，所有折角保留。NURBS 不采用 Bézier 节点，不采样、不改阶、不降阶。统一方向后两排阶数、控制点数和每个对应权重必须完全相同。两条连接边只接受两点 Poly 或两点等权一次 NURBS。
- 所有点转到世界坐标，四个角须精确重合成唯一闭环。要求一组共同的平面投影，沿 U 的每个控制线段向前，任意 U 段与任意同列跨排向量均保持严格同向的面积符号。用投影斜率的最小值与最大值检查，成本随点数线性增长。此为保守条件，可拒绝可成面的复杂轮廓。拒绝交叉、退化、方向或配对不明及数值不稳定输入。每条上限 256 点。
- 复用 surface_loft 的单一构造步骤。新建 Surface，仅对新件在编辑态原生挤出第二排，恢复物体模式后逐项核对两排的坐标和权重。V 向一阶线性，控制点相同权重使其两端直连，四边形状与输入一致。原 Loft 继续沿用旧条件。非法输入、构造失败完整回滚时返回 CANCELLED，不重放。只有原生回滚本身异常才保留撤销保护并明确警告。

## 未接入项和外部来源

performSquareSrf.mel 第 323–331 行包含曲面连续与切向约束。performStitchSurfacePoints.mel 第 67–69 行有权重和级联，stitchSrfToolScript.mel 第 32 行建立持续上下文。editcurve.cc 的 merge_2_nurb 是连接合并，不能作为带约束的缝合。performOffsetSurface.mel 第 323 行为曲面偏移，沿物体坐标平移不适合一般曲面。上述命令保留原状，避免为相同的四边面增加伪等价入口。

[Blender Curve Tools 的 surfaces.py](https://github.com/blender/blender-addons/blob/main/curve_tools/surfaces.py) 文件头 SPDX 为 GPL-2.0-or-later，依赖 bpy、bmesh、mathematics、curves，按分辨率取样生成网格顶点和面。[surface-mesh-blender](https://github.com/3Dartmodeling/surface-mesh-blender) 的说明限定 Bézier 输入和网格输出，项目使用说明不足以确认源码再分发许可。两者均未引入。原生双排可精确覆盖本次限定几何，无需插件、联网或改内核。

待集中阶段关注四条直边、带权轮廓反向、折角相同的多段线、端点缺口、权重不对应、交叉和旧 Loft。当前只开发候选。

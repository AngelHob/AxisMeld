# Curves → Modify 控制点与选项

沿用 2026-12-18-curve-smoothing 的单物体、单用户、单开放 Poly/NURBS、编辑模式连续选择至少三个可见点和原地写回路径。新增 Bend、Curl、Scale Curvature，连同原 SmoothHairCurves、Straighten 在菜单和热盒使用固定的五个选项格。另一条 SmoothCurve、曲面和变形器不变。

依据 Maya 2026 defaultRunTimeCommands.mel、performBendCurves、performCurlCurves、performScaleCurvature、performSmoothHairCurves、performStraighten 和 modifySelectedCurves 的本地参数与作用范围。Blender editcurve.cc 缺少对应的控制折线变形，Simple Deform 操作求值几何。已查 [Curve Tools](https://github.com/blender/blender-addons/tree/main/curve_tools)（GPL-2.0-or-later，依赖多个配套模块）和 [Bézier Utilities](https://github.com/Shriinivas/blenderbezierutils)（GPL-3.0，面向贝塞尔编辑），未找到能直接保留现有 Poly/NURBS 和权重的一组对应操作。用 Blender mathutils 独立实现，不引入第三方代码。

- 新三项要求 3D 曲线且选择延至末端，固定起点。用局部 Z 向上、最短旋转平行移动横向基。拒绝零长段和原路折返等方向歧义，钝角和竖直段的方位可能与 Maya 不同。
- 弯曲默认量 0.2、扭转 0，前五段渐入。曲率缩放默认 1.1、上限 0.8，按转角余弦差缩放。二者逐段保长。卷曲用四次平滑的折线参照，默认幅度 0.3、频率 1，允许改变段长。
- 原平滑默认五轮，选项系数 1 至 100 对应轮数加一。原拉直保留沿首段等长度累加；选项可调整拉直程度与是否保段长。所有长度均指局部控制折线。
- 只用固定字段，预计算后统一写回，保留额外坐标分量。对话框确认前重取来源视窗、样条与选区快照，过期、取消和无变化不提交。原主行参数不由选项覆盖，不插入重复入口。

待验：五种默认值与取消、双窗口改选、部分尾段、权重不变、撤销恢复，退化和隐藏拒绝，原两条 Smooth 分别仍可用。公共白名单与覆盖条目由集成方更新。

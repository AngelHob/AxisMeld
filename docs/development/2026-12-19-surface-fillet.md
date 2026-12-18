# 曲面圆形圆角 · 2026-12-19

Maya 2026 的 performCircularFillet.mel 允许两张 NURBS 曲面、两条等参线或两个面上点，circFilletToolScript 另有工具交互。仅对两张曲面的固定半径情形提供 surface.circular_fillet 及其选项。roundToolScript 的 roundCRCtx、freeFilletToolScript 的两条面上曲线和 blendToolScript 的左右多边链各有自己的输入和约束，均不复用此命令。

物体模式下，沿用 surface_seams 的静态、单片、双向开放夹持、单位权、无隐藏控制点和本地来源约束。世界空间控制网必须构成严格递增的正交矩形格，允许非等距分布。此时张量积 NURBS 覆盖整个矩形。两张面只允许一对共线直边有正长度重叠，取该公共段的两端，不延伸、不修剪。排除共面、极小夹角、尺度导致无法区分的边和超出任一面宽的切点。

对公共段每端 P，向两面内部的单位向量为 a、b，夹角 θ。半径 R 的切距 t = R cot(θ/2)。以 P+ta、P、P+tb 为控制点，权重为 1、sin(θ/2)、1，与 curve_axismeld_arc.cc 中切线交点权重 cos((π−θ)/2) 相同。原生 surface_loft.build_rows 生成 U 二次、V 一次夹持的 3×2 曲面，控制网按 Blender 单精度写入。无需采样三角网格或外部库。

主项和选项都显示半径与反转法线确认，默认半径为可用极限的四分之一。提交前检查原视区、物体和输入状态。仅激活生成的独立圆角面，成功后可单次撤销，原面不修剪、不绑定历史。手验留待整合后，关注直角与斜角的端点相切、反向公共边、部分重叠、超限半径、选择变化和撤销。

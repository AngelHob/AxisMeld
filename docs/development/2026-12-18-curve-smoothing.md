# Curves 的两种 Smooth 与 Straighten

固定目录中紧邻 Straighten 的 Smooth 为 SmoothHairCurves，后面的 Smooth 为 SmoothCurve。前者和 StraightenCurves 分别接 curve.smooth_span、curve.straighten。后者保留现有 curve.smooth 单次 Blender 平滑，原生可用模式、重放、曲面操作不变。只绑定命令标识，不按标签匹配，不再插入菜单行。选项框保持原状态。

本机 Maya 2026 的 defaultRunTimeCommands、performSmoothHairCurves、performStraighten 和 modifySelectedCurves 显示，默认平滑固定首尾，做五轮权重为 0.4、左右各 0.3 的同步平均。默认拉直沿首段方向保留各控制段长度，局部范围之后的点也可能平移。Blender editcurve.cc 的 curve.smooth 向邻点中值移动 1/6，不能替代该默认值。未找到旧式 Curve 编辑器的等价保长拉直。查阅 [Simplify Curves+](https://github.com/blender/blender-addons/blob/main/curve_simplify.py)（GPL-2.0-or-later）会简化和重建曲线，[Bézier Utilities](https://github.com/Shriinivas/blenderbezierutils)（GPL-3.0）侧重 Bézier 手柄及曲线长度，均不直接满足原控制点和分段长度约束。独立用向量插值和累计距离计算，无外部代码或运行时依赖。

首版限定一个本地单用户、无形态键及数据动画的开放 Poly 或 NURBS 样条，编辑模式同一连续选择至少三点，拒绝隐藏点、封闭样条和多物体。拉直必须选到最后一点，避免移动未选尾段；首段重合拒绝。按局部空间控制折线长度计算，不承诺求值后曲线弧长。当前增量程序的 SplinePoint.co 有四个分量，源码中的 RNA 定义为三分量，weight 另外可读。运算始终只用 xyz，回写保留已有的全部额外分量。仅写变化点的坐标，保留 NURBS 权重、选择、阶数、半径和扭转。写入前完成全部计算，单步撤销，不加入最近命令。

model18 以非单位权重实测。三点 (0,0,0)、(1,1,0)、(2,0,0) 平滑后中心 y 约 0.01024。折线 (0,0,0)、(2,0,0)、(2,3,0)、(2,3,4) 拉直后 x 为 0、2、5、9。权重均未改变，撤销恢复原坐标。未选尾点时拉直禁用，原曲线平滑仍可用。

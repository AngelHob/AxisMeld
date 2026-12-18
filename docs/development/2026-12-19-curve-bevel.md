# Surfaces → Bevel / Bevel Plus

Maya 2026 defaultRunTimeCommands.mel 把两个命令放在曲面菜单。bevelSetOptionVars 和 bevelPlusSetOptionVars 的默认直壁高度分别为 1 和 0.25，两端倒角宽度和深度均为 0.1。按 [Bevel 说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-41CF412E-7497-4797-AA19-FE45300D4B12.htm)，直壁高度不含两侧倒角。按 [Bevel Plus 区别](https://help.autodesk.com/cloudhelp/2017/ENU/Maya/files/GUID-347C23AB-D9D9-4AF2-B7E5-6F91C98936E6.htm)，加强版封闭两端。Curves → CV Hardness 需要插入或移除局部多重节点，不能用贝塞尔手柄、重复控制点或全局样条顺序替代，仍保留灰项。

只接受物体模式的一个本地闭合凸轮廓，位于自身 XY 平面，允许整体旋转。复用 surface_planar 的可见性、样条求值和简单轮廓检测。已有倒角、挤出、偏移、锥化、局部截取和非单位点半径不接管。参数按源局部长度。保留源，复制临时数据后使用 Blender 2D BOTH、ROUND、extrude=高度/2 和 bevel_depth=宽度。curve_bevel.cc 在 BOTH 时给出两段四分之一圆与中间直壁，NONE 会闭合成管，不能用于开口边。提取原生求值的非水平四边形侧带，将直壁之外的轴向距离按深度/宽度缩放。两侧对称，整高等于直壁高度加两倍倒角深度。输入和输出坐标以源局部原点为基准，世界变换烘入结果几何。

普通版保留两个开口，Plus 使用 BMesh holes_fill 封两个平端。只发布独立可编辑多边形，保留原曲线，无材质或历史连接。限单环、无孔、无内凹，分段 1–8，轮廓最多 8192 个求值点。选项弹窗重新核对源窗、集合、源对象、几何和矩阵。失败清理本次临时数据，单步撤销。与已有沿曲线生成圆管的 curve.bevel_geometry 分开。

待验两菜单和选项格、圆形及矩形、单段斜切及多段圆角、不同宽深与总高度、开口和封盖边界、撤销、拒绝已有几何设置和失效弹窗。

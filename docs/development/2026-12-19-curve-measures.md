# 曲线参数与部分弧长

Maya 2026 的 defaultRunTimeCommands.mel 3914–3924 分别调用 paramDimContext 和 arcLenDimContext。[官方测量说明](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-0BA9D4C6-3DD6-4D80-9752-39A36205F57F) 要求落点拖动，从曲线起点量到所在参数。此处仅支持物体模式经典曲线，悬停或左键拖动显示读数，松开报告当前结果。临时读数不创建定位器、注释或撤销步骤，Esc 取消。无曲面 U/V、持久跟随及编辑目标能力。

复用 C 键现有 snap_object_project_view3d、投影极小值、裁剪和遮挡判断。仅传 axismeld_curve_only，保持 Make Live、键位与原 snap_point 结果不变。在临时输出保存胜出样条的序号、区间和局部 t。按原样条起点独立计量，折线和贝塞尔参数为零基段号加 t，NURBS 取原节点参数，均不以弧长比例替代。循环接缝和重合投影按原拾取先后，可能多解。目标范围与 C 键一致，排除修改器、形态键、编辑中对象等。

BKE_nurb_calc_length 只能量整段局部长度。部分世界长度改用 Blender 现有贝塞尔插值、NURBS 正权重基函数与 length_parameterize::accumulate_lengths，先按命中矩阵线性部分变换，再逐跨加密到相邻两轮相对差不超过 1e-4。直线直接取距离。仅计算至命中位置，长度明确标为近似，按原生尺子场景单位显示。单跨最多 256 段，单次至多 262144 个曲线采样；超预算或未收敛不报伪数值。不引入第三方代码。

入口 view3d.axismeld_curve_measure(arc_length=True/False)，仅 INVOKE，无 UNDO，集成方绑定 ArcLengthTool / ParameterTool。待验直线非均匀缩放、四分之一圆、非单位节点区间、短弧及循环接缝、透视遮挡、多样条、两视窗、拖动及空白松开、单位、Esc、离开视图与原 C/Make Live 交互。验证暂缓。

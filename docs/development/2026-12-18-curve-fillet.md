# 共端点直线倒圆

曲线菜单 CurveFillet 仅在两条独立可见的两点开放 Poly 线段上提供此受限适配。活动对象给出弧的起侧。世界坐标必须恰有一个共端点，拒绝退化、近平行、重叠、形态键、几何修改器、截面等歧义输入。保留两条源线及其变换，不自动修剪或焊接。选择半径后才创建。对话框打开期间若源线、活动侧、几何或目标集合变化则需重新选择。半径为场景单位，拒绝切点超出线段及靠端点过近的结果。首版不支持求延长线交点、非线性双切、选择多解、周期曲线或精确有理圆弧。

在单个新 CURVE 对象上按外端点、公共点、另一外端点写入三点开放 Bézier，使用 VECTOR 手柄。原生 [Fillet Curve](https://github.com/blender/blender/blob/main/source/blender/nodes/geometry/nodes/node_geo_curve_fillet.cc) 默认 Bézier 模式，禁用限制半径。由 Blender [fillet_curves.cc](https://github.com/blender/blender/blob/main/source/blender/geometry/intern/fillet_curves.cc#L295-L359) 生成两个相切点和弧手柄。通过当前分支 scripts/modules/_bpy_types.py 的 evaluated_geometry 读取结果的曲线组件，确认只有一条四点曲线、两端未动、中间两点各在线段内且内侧手柄相切。直接复制中间两点及原生手柄，不求解圆心、不重采样。删除自建修改器和节点组，将同一新对象留为独立两点三次 Bézier 弧。弧只在端点严格相切，内部是近似，转角大时偏差增加。不经网格，无额外临时物体。支持原生重做面板调半径，无持续依赖。失败清理自建资源，维持原选择。

调研依据为 [curve_cad](https://github.com/Lichtso/curve_cad/blob/master/cad.py#L20-L39) 的拐角处理、[blenderbezierutils](https://github.com/Shriinivas/blenderbezierutils/blob/master/blenderbezierutils.py#L7414-L7433) 的 Bézier 控制点编辑和 [OCCT 双边圆角](https://github.com/Open-Cascade-SAS/OCCT/blob/master/src/ModelingAlgorithms/TKFillet/ChFi2d/ChFi2d_FilletAPI.hxx#L18-L73)。前两者为 GPL-3.0 插件，主要修改已有样条。后者为大型 CAD 依赖，许可见[说明](https://github.com/Open-Cascade-SAS/OCCT#license)。本方案不引入外部代码。

登记 curve.fillet_segments → axismeld.curve_fillet_segments，OBJECT，two_objects，父操作器持有 UNDO。私有窗口已验证两条单位线段同起点、直角、平移、半径 0.25 的切点和相切手柄、半径 2 被拒、一次撤销及无新增节点组。使用实际弹窗、RNA 填值和回车。反向端点、近邻不接触、复杂变换和重做见 L04。

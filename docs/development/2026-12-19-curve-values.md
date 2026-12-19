# 可确认的曲线点半径和软体目标权重

保留 curve.radius 和 curve.weight 的即时操作、默认值 1.25 和 0.75，以及 Blender 现有菜单和重做入口。editcurve.cc 的 CURVE_OT_radius_set 与 CURVE_OT_spline_weight_set 允许调节，但 modeling_shapes.py 正文始终传固定参数。wm_operators.cc 的 WM_operator_props_popup 使用自动重做。新增 curve.radius.options 与 curve.weight.options 由 maya_options.extension_options 贴回原行，复用同一个原生确认窗口，改数值时不预写。无 Maya RTC，不新增独立菜单行。

仅适用 EDIT_CURVE。沿用 curve_edit_options._target 对单条、本地、静态、无形态键的限制。两个原生算子遍历全部编辑物体并按选中标志写入，忽略隐藏标志。因此拒绝多物体、隐藏已选点、仅选手柄的点。确认时重读来源、选择、坐标与原值，变化即取消。只调用对应原生 EXEC_DEFAULT，撤销由外层持有。半径允许 0 至原生上限，软体目标权重限制 0 至 1。保持 NURBS 有理权重和 R12 的独立曲面/曲线入口不变。

集中验收使用 R3 的 curve_values。核对扩展行配对、确认前不写、取消、非默认值、过期选择、未选点和有理权重保留。

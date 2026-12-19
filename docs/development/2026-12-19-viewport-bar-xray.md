# R19 视窗按钮行的骨骼选择透显

## 源码判据

space_axismeld_view.draw_buttons 在材质预览和渲染视图只给 EDIT_MESH、POSE 启用 X 射线，悬停时总提示普通 X 射线。space_view3d._toggle_xray_operator 用活动物体的 mode 判断按下状态，姿态模式和带姿态骨架的权重绘制都读 overlay.show_xray_bone。这里 Object.mode 为 WEIGHT_PAINT，Context.mode 为 PAINT_WEIGHT。

view3d_edit.cc 的 toggle_xray_exec 对上述两种状态只切换 V3D_OVERLAY_BONE_SELECT。screen_context.cc 的 screen_ctx_pose_object 与执行路径都取 BKE_object_pose_armature_get，无须自己查找修改器。按当下的判定，权重绘制时实体视图可点但提示没有说明影响拾取，切到材质预览后可操作的同一骨骼选取开关被禁用。

## 范围

仅修正 Maya 紧凑按钮行这一处。骨骼目标下提示“骨骼选择透显”，允许原生按钮处理全部着色模式。保留原来的普通网格及其他模式条件。虽然原生操作器可以改写其它编辑模式的位，不能由此保证对应绘制与拾取都有效。本次不扩大这些分支。

沿用原生按下状态、图标、上下文、操作器及独立的视窗属性。总叠加、骨架显示、选择、工具与上行着色菜单不随按钮自动切换。保留原生变换控件宽度、文字与原有顺序，不增加常驻项。

## 待验

R3 的 r19_bar_xray 在临时骨架与权重绘制对象上读取按钮实际使用的条件和帮助文本，调用原生操作检查只有骨骼透显改变。为避免启动额外渲染，直接给判定传入材质预览模式。另需人工在材质预览下确认真实悬停、按钮高亮和点按，兼容布局与普通物体模式保持不变。

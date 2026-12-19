# 滑动边工具的中键操作提示

[Maya 2026 滑动多边形边](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-A7C41EA4-3249-4A24-A0AA-788D1F7D3DBF) 的 Slide Edge Tool 使用中键拖动所选边。文档另外列出 W/E/R 的 Ctrl+Shift+中键约束，以及 Shift 沿法线移动。本项不改这两类动作。拖动中按 Ctrl 临时解限是 AxisMeld 对 Blender 限制拖动范围的适配。

blender_default.py 的 km_3d_view_tool_edit_mesh_edge_slide 绑定左键拖动、release_confirm=True。industry_compatible_data.py 在 keymap_transform_tool_mmb 中保留左拖，复制为无修饰中键 PRESS，继续使用松开确认。AxisMeld runtime.load 继承此键图；axis_drag 和 edge_drag 仅在 Move、Rotate、Scale 工具表中。保留 PRESS 原时机，无需额外 CLICK_DRAG，亦不改原有属性。wm_keymap.cc 的 wm_keymap_item_equals_result 比较未设属性，直接给默认条目增加标记可能影响旧用户差分匹配。

原生接线建议仅在 Maya 布局及预设、3D WINDOW、EDIT_MESH、builtin.edge_slide 的当前工具键图、原厂未改的 transform.edge_slide 以无修饰中键按下并启用松开确认时，向本次调用的属性副本传 axismeld_slide_drag=True。不要写回 keymap item、工具属性或持久化上次操作；从其它入口执行时保留 Ctrl 原义。原生部分由主线程接入。

这里只改右侧滑动边工具设置。沿用当前 Maya 布局门槛，且仅当专用属性可用、当前用户有效键图中唯一裸中键是上述原生条目时提示。未开限制范围时不提示 Ctrl 解限。左拖、Alt 导航、用户改键、普通布局、菜单命令和工具栏布局保持原状。

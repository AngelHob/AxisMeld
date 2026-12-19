# 偏移循环边的输入与设置

AxisMeld 键图沿用插入循环边的冲突处理。仅在 Offset Edge Loop Cut 的唯一、启用且无修饰的左键 PRESS 宏前插入 mesh.loopcut，置 axismeld_place 与 axismeld_offset 为真。没有既有 Shift 左键手势时再插入同参数的 Shift 按下。保留原生宏、原工具图标和空 widget，未接管时由原生调用放行。当前工具菜单走现有 Ctrl+Shift+右键和用户改键，直接交 tools.offset_loop，不添加热盒目录。

两种循环边共用工具 UI 的布局条件、边流与强度、自动完成和新边软硬。偏移设置绑定 mesh.offset_edge_loops_slide 内 MESH_OT_offset_edge_loops 的独立属性，不借用插入循环边的数值。非滑移时在工具栏及侧栏显示放置方式和快速单击偏移比例。关闭自动完成后的首条提示强调连续点选中心边，其余全环选择、移除、确认和取消手势共用。

SLIDE 沿用 TRANSFORM_OT_edge_slide 的旧设置，并显示原生 use_cap_endpoint 的绕端点延伸开关。非 Maya 界面沿用原生滑移设置，不显示专用放置选项。默认值、按下拖动、预览和撤销由原生编辑器负责。

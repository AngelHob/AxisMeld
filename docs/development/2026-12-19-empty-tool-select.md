# 无选区时的切分工具框选

延续 2026-12-16-tool-select。Extrude Region、Spin 及通用 normal/free 手柄组（Inset Faces、Bevel、Edge Slide、Vertex Slide）已声明 WM_GIZMOGROUPTYPE_TOOL_FALLBACK_KEYMAP。wm_event_system.cc 根据手柄命中和备用工具设置排序，保留原逻辑，不在这些键图前重复注册。

Bisect 没有手柄组。Industry Compatible 从 blender_default 继承其普通左拖并另加中键。只在 Maya 生成键图该原项前追加一个受限的单步宏。原生宏将触发事件原样传给 VIEW3D_OT_select_box，保留按下坐标、阈值、Esc、遮挡和撤销，不重新合成鼠标事件，不切换工具。宏拖动期间按其他工具的交接不作额外保证，应先释放或取消。

实窗确认切分没有手柄且不带 TOOLREF_FLAG_FALLBACK_KEYMAP。wm_toolsystem.cc 在激活时清空它的 idname_fallback。轮询优先采用有效的工具记录，记录为空时按 space_toolsystem_common._activate_by_item 的规则读取选择工具组，未指定时默认框选，已指定套索或其他工具时让行。读取过程不向 Q 的轮换组写入默认值。

仅 Maya 预设和布局、当前 3D 主区域、单网格纯组件域、点边面选中数均为零、备用工具为框选并启用备用拖动时接管。此时切分没有可切目标，故不扫描场景或投影几何，允许从空白或未选组件上起拖。已有选区、混合域、其他备用工具、原生预设、插件工具、修饰键及点击保持原行为。生成时只匹配原生无修饰左拖，运行时让出已改键、禁用或冲突的原项与备用框选绑定。仅宏注册时指定一个原生步骤。首次实窗退出发现 bpy.types.Macro 没有普通操作器元类提供的 is_registered。由 AxisMeld 的 register 和 unregister 对称管理宏，注销时检查类自身的 bl_rna，与 Blender 对普通操作器的判断一致。不改 Blender 的全局卸载逻辑。

待验无选区切分框选、选中后切分、用户改键、撤销、兼容界面和六个原生工具的备用选择。此处依据源码设计，运行验证后置。

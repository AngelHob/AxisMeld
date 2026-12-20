# T 键展开视图内编辑器

沿用[默认物体操纵器](2026-12-19-default-manipulator.md)与[视图内编辑器](2026-12-20-inview.md)。只扩展 transform.show_manipulator 的固定调用列表。原有工具调用排在前面，新调用 ui.axismeld_in_view_editor 只声明物体与网格编辑模式，不登记第二个快捷键。

1. 物体模式优先解析当前选择的会话预设。已指定但不一致、不可用或工具操纵器被隐藏时维持旧回退，不用基本体编辑器替换预设。
2. 没有优先预设时，要求来源为当前 3D 视图窗口区域、用户允许显示最后操作浮层，且原生 poll 确认当前区域的最后操作是可调网格基本体。只 EXEC_DEFAULT 展开，不执行重做、不新建几何、不改显示偏好。旧宿主缺少此入口时让行。
3. 现有 interaction_keys.MODELING、keymap_targets 和 axismeld.command 保留改键冲突、模态保护和不可用时 PASS_THROUGH。Ctrl+T、F9、其他编辑器与原生 T 回退不变。显示菜单继续控制 show_region_hud，仅补充用途说明。

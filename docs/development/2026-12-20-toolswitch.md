# 工具切换使用与按键派发相同的视口命中

沿用 [统一交接工具](2026-12-15-tool-handoff.md) 和 [拖动中的按键策略](2026-12-15-drag-keys.md)。在 Maya 预设下，键盘接力应当且仅当鼠标实际指向当前模态编辑所在的 3D 内容区、目标工具键有效且旧操作同意交接时才结束旧操作。

## 断点

- windowmanager/intern/wm_event_system.cc 的 wm_event_tool_handoff 通过 BKE_area_find_region_xy 判断来源。blenkernel/intern/screen.cc 只按链表次序返回首个包含坐标的区域矩形。悬浮工具栏、侧栏或标题的矩形可能覆盖实际露出的视图。相反，排在内容区之后的重叠控件也可能被忽略。
- 同一按键在旧操作收尾后经 wm_event_do_handlers_area_regions 派发，实际使用 ED_area_find_region_xy_visual。editors/screen/area_query.cc 的 ED_region_contains_xy 会识别标题空隙、面板内容边界和页签栏。view3d_axismeld_hotbox.cc 也按此区分工具键来源。两种判断不一致会导致露出的内容区无法交接，或旧操作在接收方并非当前内容区时被提前结束。

## 处理范围

仅将共享交接函数内键盘来源的命中查询换成派发时使用的视觉命中，仍严格比较同一个 ARegion，不能跨四视分区、区域或编辑器。仅在既有 Maya 工具来源、键盘首次按下且没有导航时查询。命中真实侧栏、HUD、标题按钮或页签时按原生事件归属处理。不会新增点击穿透、模拟键、队列或补发。

保留指定按钮交接的 chosen 路径，保留用户模态映射、实际胜出键位、原有 Ctrl+D 局部处理、输入数字、拖动、自动重复、Esc、文字编辑和撤销规则。改动只修正区域判据，不承诺其它模态拦截下强制切换工具。

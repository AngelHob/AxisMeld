# W/E/R 工具菜单与独立工具设置页

2026-12-20

Maya 的三个变换标记菜单末项均为 ToggleToolSettings。沿用 2026-12-15-tool-sidebar.md 的本视区开关约定。修改菜单的工具选项格经 space_axismeld_dock.menu_panel 排除已独立停靠或浮动的 Tool 页，但按住菜单只查活动工具和通用视图操作器。view3d_buttons.cc 的 axismeld_tool_sidebar_set 允许首次显示时尚无分类的侧栏，此时若 Tool 已移出，本地仍可能切换到缺失分类、展开侧栏或覆盖返回页。

仅在 adapter.available 的 view.tool_settings 分支中，先保留原工具归属判定，再读 Area.axismeld_tool_settings_detached。该原生属性按来源窗口族查找 Tool 页，包含非活动页签。复用已有双语禁用原因。hotbox_runtime 构造快照和 adapter.run 执行前均经过此处，释放时仍由 C++ 复核原窗口、区域和活动工具。无需保留独立窗口指针、主动聚焦或写入布局。

独立页仍由窗口菜单显式找回。重新停靠回本区后沿用原切换和返回状态。只处理已分离的 Tool，不改变锁定布局规则、普通展开/折叠、图标双击、命令绑定或变换交接。待验覆盖同窗口非活动独立页、子浮窗、其他主窗口不误禁、菜单展开后分离与归还后的页签往返。

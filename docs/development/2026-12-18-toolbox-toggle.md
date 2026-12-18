# Windows → UI Elements → Tool Box

Maya 的 ToggleToolbox 绑定唯一 M3 命令 display.toolbox，主菜单和热盒共用状态、可用性和执行。沿用状态行、工具架的主窗口及锁定判断。勾选通过只读 Window.axismeld_toolbox_visible 查询既有 ED_axismeld_toolbox_visible，锁定时仍能显示真实勾选。不在 axismeld_hidden_bars 写入任何新位。

workspace.axismeld_toolbox 只操作当前正常 Maya 主窗最左侧、活动且非折叠的 Outliner 左对齐 TOOLS。仅允许一个明确的工具箱目标，不创建大纲窗口，不展开停靠，不变更标签、编辑器、工具架或视窗 T 栏。没有工具区、多个候选或当前太窄无法显示时拒绝。复用 set_visible、ED_region_visibility_change_update 管理原生状态、事件和尺寸。区域恢复仍按既有 tools、tools_width，显式保存隐藏的工具区也需创建并维持隐藏，否则下次无法恢复。未声明工具区的普通大纲不添加。原有 view3d_buttons.cc 的重复工具栏自动收起与恢复策略不变，用户手动状态继续由它管理。

隔离主窗口从主菜单关闭工具箱，热盒恢复，工具区域宽度从 44 像素收起再回到 44 像素。独立停靠、多窗、保存和重开归 L03。

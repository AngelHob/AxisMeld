# 窄栏中第三方 UIList 的滚动归属

已有 sidebar-navigation 覆盖页签查找，channel-addons 和 sidebar-panels 已允许附加、固定及实例根面板并入双区。剩下的冲突出现在这些面板使用原生 template_list 时。interface_handlers.cc 的 region_handler 通过 listbox_find_mouse_over 取得已按 channel_stack_hit 裁切的列表，并优先传给 handler_panel_region。后者的 channel_stack_event 对无修饰滚轮及 MOUSEPAN 一律返回 BREAK，即使所在分区没有溢出。后面的 handle_uilist_event 因而收不到普通滚动。窄栏中列表占满内容区时，外层与列表自己的滚动需要明确分工。

在 interface_panel.cc 的原生滚动条、类别页签处理后和双区处理前，只对双区内实际命中的原生 ListBox 判断是否还有同方向行程。依据 template_list 使用的 height、visual_height 和 list_scroll。存在行程时返回 CONTINUE，交还 region_handler 里原有的列表事件处理和提示清理。列表到头、全部行已可见或没有列表时，继续走原分区。触控板只看原始 Y 位移符号，WM_event_absolute_delta_y 与 handle_uilist_event 的反向标志合并后向下滚动对应原始 Y 正值。不提前调用 pan_to_scroll，保留原生累积且不重复处理。

不写列表偏移、不改变选择、滚动条拖动、分隔比例、页签菜单、Ctrl/Shift 操作、弹窗、普通 Blender 侧栏或未启用双区的搜索与拖排。范围只到原生 UIList，不猜测插件的自绘控件。待验窄栏长短列表、触控板与反向设置、过滤后边界、跨区遮挡、固定插件和原生布局。

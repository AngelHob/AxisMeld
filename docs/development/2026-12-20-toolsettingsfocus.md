# 从变换标记菜单找回已分离的工具设置

view.tool_settings 的本地动作会切换侧栏，已分离时 R232 禁止打开空白页。Windows 菜单已有安全的显式定位路径。Area.axismeld_tool_settings_detached 只说明同窗族有独立 Tool 页，不能单凭此值认定目标属于当前工作区。

本次只允许 tools.move_menu.options、tools.rotate_menu.options、tools.scale_menu.options 在工具匹配且通过 Windows 菜单预检时请求查找。原生热盒已在提交时核对所点行、来源和实际活动工具。分离分支复用 _after_hotbox_release 的来源令牌与窗口守卫，在真实释放后再次检查来源模式、活动物体身份、变换工具、预设和分离状态。若切换工作区、换工具、关页、拖回或有新模态则放弃，不改回本地页。

最终沿用 screen_dock.cc 的 panel_editor_category 和 panel_editor_window。只认同窗族、同工作区、同场景和视层里的唯一 Tool 分类，原生忙碌与锁定收拢检查保留。匹配不到时不做名称猜测，不创建新页。独立窗口能否置前由宿主决定。原侧栏切换、工具双击、工具激活选项、普通 Windows 导航和历史记录保持原行为。分离后的延迟定位不写入最近命令。

待验包括已遮挡浮窗、同组非活动页、锁定收拢、另一工作区同类页签、释放前切换工具与关闭窗口。

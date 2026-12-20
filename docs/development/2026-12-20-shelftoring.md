# 从工具架或工具箱分配个人标记菜单方向

在工具架 _popup_commands 的提前返回之前调用 draw(layout, context, tab, index, item)。工具箱 _status_context 的 axismeld_toolbox_add 分支末尾调用 draw_toolbox(layout, context, add_key)。两者仅增加右键菜单操作，复用同一确认框，不改变点击、拖放、热盒访问权或工具状态。

以当前工具架的真实 key 或工具箱的固定工具按钮为来源。仅接受 zone_actions._TARGETS 唯一反查的命令，正文菜单槽拒绝参数预设、选项和弹出组，按钮自定义外观不参与匹配。原生工具使用 shelf._binding_id 或 MESH_TOOL_IDS 精确匹配 builtin 工具 ID。fit 对应 Frame Selected。原生 poly_build 不映射至不同的 axismeld_quad_draw。工具箱最近工具重新解析同一工具 ID，拒绝来源失效。网格工具保留个人环原有的编辑模式限制。

打开确认框后从现行配置显示四套个人菜单与八个方向，需明确选择落点，提示原动作、子环和自定标题。重复分配同动作保留标题且不写；替换时仅移除该方向旧标题，不复制工具架样式，也不修改其他方向或区域分配。来源按窗口、工作区、屏幕、区域、场景、工具架修订及原槽重取。确认前再核对工具架磁盘修订、热盒配置和写入范围。沿用 hotbox_runtime.apply_marking 的文件或会话策略，点击取消不保存。

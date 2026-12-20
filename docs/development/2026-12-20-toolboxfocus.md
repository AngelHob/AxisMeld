# 从左侧工具箱查找当前模式的原生工具

2026-12-17-single-toolbox.md 要求默认单列，允许手工打开 Blender 原生工具栏。2026-12-19-toolbox-recent.md 将最近工具限制在内建非固定工具。当前 toggle 点击只切换 3D 视区工具栏，插件工具或折叠子组内的工具通常需要展开另一列或借助额外快捷键。保留这个左键行为，在同一按钮现有右键菜单增加“查找当前模式工具…”，提示文字指向该入口。工具架上的相同操作不加项目。

Blender WM_OT_toolbar 会按所在编辑器生成快捷键和弹出工具栏，工具箱自身在大纲视图。采用现有 menubar_runtime 的来源机制，在真实 3D WINDOW 中用原生 ToolSelectPanelHelper.tools_from_context 和 _tools_flatten 取得能被 WM_OT_tool_set_by_id 查到的工具。只列本模式已登记工具，含子组与插件，按原顺序列译名、原名及标识；标注活动项。搜索由 WindowManager.invoke_search_popup 提供，不自行解析命令、执行图标回调或显示第二栏。

原菜单、搜索打开和确认均核对来源视区、工作区、模式、活动物体及工具；确认复取当前清单，拒绝错窗、换模式、已移除工具和不可用来源。用 popup_choices 与有界窗口请求持有纯值，文件重载和注销清空。不重放输入文本，只将原工具 ID 交给 wm.tool_set_by_id，禁用轮换。没有当前模式工具时不进入其它模式，不修改工具架、原生按键和 UV 工作区。

# R312 可撕菜单的原生行

浮窗负责解析原菜单与原行、复核父窗口及来源视区并切回 3D WINDOW。本模块不记录状态，也不保存传入的命令字符串。仅处理顶栏原有的 native、native_group、animation_native、rigging_native、skin_weight、help_operator 和 engine_selector。以 space_axismeld_menubar 的目录原行、固定动画与引擎投影、帮助菜单现时投影作为依据。未匹配或来源不符时取消。

标题使用顶栏翻译上下文，原生组优先用 workspace_native_groups.GROUPS 的组名。直接菜单仅调用已登记的宿主；动画和骨架沿用现有模式与可用性保护。引擎使用顶栏注册的动态枚举菜单。其余项目在父视区通过 popup_menu 复用 _draw_item，仅绘制这个节点并保留原生参数格、子项范围及禁用条件。首次点击只打开 UI，实际命令仍需用户在弹出菜单内选取。无新类、键位、常驻状态或自动执行入口。

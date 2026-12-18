# 热盒自定义菜单集与快速收藏

Maya 2026 startup/HotboxControlsMenu.mel 第 222–225 行单独切换 customMenuSetsToggleMenus，HotboxMenus.mel 第 235 行恢复，createGlobalOptVars.mel 第 124 行初值为 true。AxisMeld 继续沿用既有配置，新增入口默认关闭。选项建议标作“显示自定义菜单集（快速收藏）”。本次复用 Blender 已有菜单收藏，范围不含 Maya 菜单集编辑器、用户脚本文本或工具架。工具架按钮的排布、命令身份、右键选项与本功能各自独立。

## 保存和调用

Blender 的 SCREEN_MT_user_menu 是默认键位 Q 的快速收藏，ED_screen_user_menus_find 按模式合并 3D 编辑器、顶栏和属性编辑器的个人收藏。继续从原生按钮右键增删并使用 Blender 用户首选项保存，不改 Q 键。保存的菜单、操作器及参数、属性和分隔线交由原生菜单显示。配置和快照不持有任何收藏名、表达式或操作器参数。

在 screen_user_menu.cc 新增内部 screen.axismeld_quick_favorites。poll 要求 3D 视区，检查收藏中能找到已注册的操作器、菜单或当前上下文能解析的属性。忽略分隔线和失效引用。共享属性解析，使用局部路径副本避免预检暂写偏好。只读预检不执行收藏、不加载资产、不调用被收藏命令的 poll。原生绘制负责具体命令的灰显与资产可用性。执行时仅通过 Blender 的 popup_menu_invoke 弹出固定的 SCREEN_MT_user_menu。

hotbox_custom.root(context) 在当前上下文有内容时返回 custom 根与唯一一级命令 custom.quick_favorites（hotbox.quick_favorites）。否则返回 None，调用者应从本次快照的 rows 去掉 custom，保留已保存的偏好。仅主空格热盒且用户勾选时调用。fit_menu_sets 已按每项实际宽度布局，一级命令可直接松开执行，无需额外目录。关闭热盒后走原有保护和派发，run 再检查来源和原生可用性。配置层负责限制固定父子路径、命令、勾选和当前模式，不分配历史重放或自定义脚本权限。

待验空收藏、操作器保存参数、菜单、属性、分隔线、失效插件、切换物体和网格模式、当前语言宽度、临近边缘、与专业行及中心右键并存、热盒释放后取消、重开保留偏好和原 Q 工具切换。按约定未编译或运行。

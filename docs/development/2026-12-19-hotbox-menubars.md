# 热盒窗口选项中的主菜单和面板菜单

Maya 2026 HotboxControlsMenu.mel 分别调用 toggleMainMenubar 和 toggleMenuBarsInAllPanels。后者遍历各面板，跳过固定的材质查看器。AxisMeld 保留现有工作区与 Blender 兼容边界，仅控制自己的 Maya 菜单。

- window.main_menubar 复用 screen.axismeld_bar 的 MAIN_MENU。工作区 axismeld_hidden_bars 新增隐藏位 64，旧配置默认显示。只收起 TOPBAR 左栏的 Maya 菜单标题，不删除、压缩或移动顶栏区域。左端兼容菜单保留“完整主菜单”和“用户界面元素”中的主菜单恢复项，右端工作区、锁、报告不变。原 Blender 菜单集和普通布局不读取该隐藏位。不纳入现有五栏的隐藏、显示和恢复掩码。
- window.pane_menubars 仅处理当前主窗口与同工作区直接浮窗中的常规 VIEW_3D。space_view3d.py 把六个菜单放在 TOOL_HEADER，按钮位于 HEADER。只经已有 show_region_tool_header 对每个视区设置菜单行；show_region_header 会连带隐藏两行，禁止写入。原先连按钮行都隐藏、临时、全屏、非三维和其他主窗不参与。全开时统一收起，混合或全关时统一打开。保留原单视窗恢复命令。这是对当前视区的批操作，不给未来新面板强制写偏好。
- 两项使用当前状态，不保存热盒打开时的目标列表。锁定时只显示状态，执行重新核对可写性。批量设置仅对变化项执行，失败逆序恢复本次已写项。无需场景撤销。原生操作只切主菜单位，面板项不使用全局配置。主菜单状态随同一工作区共享。

调用 menubar_visibility.available、state 和 run，分别读取能力与说明、复选状态和执行结果。统一验收应包含隐藏主菜单后从左端找回、锁定与兼容布局、原有栏位恢复、双窗及浮窗混合状态、两行分别隐藏和恢复，不运行重复验收。

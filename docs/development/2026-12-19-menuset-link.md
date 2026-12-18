# 热盒“仅显示”与当前菜单集 · 2026-12-19

Maya 2026 的 scripts/startup/HotboxControlsMenu.mel 在五个专业 Only 命令中先只保留对应行，再调用 setMenuMode。普通 Show/Hide 和全部显隐只改变热盒。现有 AxisMeld 只有前半步，本次补齐明确的 Only 操作；取代 2026-12-19-hotbox-rows 与 hotbox-menu-sets 两文中“Only 不切换顶部”的约定。

- 在 AXISMELD_OT_hotbox_setting 的热盒设置成功后，仅当专业行 id 合法、提交后实际显示的专业行恰为目标行、当前为 Maya 3D 视图且未显式选用 Blender 菜单时，调用与 F2–F6 相同的 axismeld.menu_set。即使当前已只显示该行，用户再次选择 Only 也能让顶栏重新与之对齐。
- 复用 WindowManager.axismeld_viewport_menus 原有会话范围、顶栏及状态行重绘和现有保存工作区逻辑。其他已共享此状态的窗口仍按原有机制更新。不新建配置，不写场景，不新开菜单，不改变隐藏栏位，不因启动、恢复布局、重载文件或首选项更新而切换。
- F2–F6 和状态行下拉仍可独立切换顶部，不会清掉个人多行设置。公共行、面板行、自定义行均保留原有选择。没有新增“自动”入口。热盒文件保存失败时不切换，顶栏操作异常时保留已生效的行设置并明确提示。

待统一实窗确认五个专业 Only、原本已独显但顶部另选、普通显隐、多行、兼容菜单与不可写配置。

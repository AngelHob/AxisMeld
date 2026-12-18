# 主视窗 Alt+2 与 Alt+5

本机 Maya 2026 scripts/startup/hotkeySetup.mel 770、772 行及 namedCommandSetup.mel 395–400 行由 defaultRunTimeCommands.mel 20137–20145 行调用 scripts/others/createModelPanelMenu.mel 的 togglePolygonsOption 和 toggleWireframeOnShadedOption。两者分别反转当前面板的 polymeshes 和 wos。

| 默认键 | 现有命令 | 边界 |
|---|---|---|
| Alt+2 | display.viewport_mesh | 当前视窗 Mesh 类型可见性。不写物体隐藏、选择锁或集合状态 |
| Alt+5 | display.wire_overlay | 与着色热盒一致，实体、材质或已渲染视图开启叠加时才切换。其余状态放行 |

保留 M3 声明模式和改键机制。modeling_registry.keymap_targets 将这两个操作放在 Object Mode、Mesh、Curve、Lattice。Blender 默认数字集合模板只在 Outliner 调用，雕刻 Alt+2 细分不属于这些模式。原 2、5 与 4/6/7 不变。Shift+F、Shift+A、Ctrl+A 已绑定。Alt+B 用于 Blender 裁剪框，Alt+1/4 缺少同义过滤，均不接。

升级保护只覆盖这两个新增的默认组合。实测旧版个人层给边模式分配 Alt+2，并把旋转改为 F14 时，旧冲突检查会整层回退到 E。按层计算未显式指定的新增键，如果用户已占用，则该默认键暂时不绑定，仍保留菜单入口。上层释放后重新计算。显式禁用仍有效，两条显式改键冲突继续整层回退。只调整内存中的映射，不改用户文件。

switch09 从真实按键验证两个开关及其恢复，关闭叠加后 Alt+5 未改变后台线框设置。增量配置用例验证原键占用、恢复、显式禁用、用户之间冲突和输入原件不变。

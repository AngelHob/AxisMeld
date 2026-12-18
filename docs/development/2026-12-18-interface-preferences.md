# 窗口菜单与热盒的首选项

Maya 2026 的 defaultRunTimeCommands.mel 第 7416 至 7420 行调用 preferencesWnd "Interface"。主菜单已有原生 windows.preferences，空格热盒中的对应行仍不可用。两处都使用 Blender 的 screen.userpref_show，明确选择 INTERFACE。该页已有 AxisMeld 和 Blender 兼容界面选择器。只进入设置页，不更改或保存选项。保留原生编辑菜单、齿轮入口、专页和用户快捷键的现有参数。

switch11 从键位页经热盒进入界面页，关闭后保留原界面模式。菜单绘制检查确认同样指定 INTERFACE。此次没有保存任何用户偏好设置。

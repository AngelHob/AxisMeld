# 热盒撕离目标

[Maya 2026 热盒说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-06174D85-0B39-4EAD-B814-D1E06C3344AE.htm) 允许从菜单顶部撕离线打开独立窗口。AxisMeld 复用已有顶栏菜单浮窗。本模块只确定能交给浮窗的静态目录 ID。

- 在两套目录初始化后调用 `hotbox_tear.parent_links(bar._CATALOG, hotbox_catalog.default_catalog())`。前者是完成工作区拆分的 `build_workspace_menubar()` 返回值，仅取 menus。后者用插入最近项、应用上下文及翻译之前的分组根。返回普通字典，调用方可在两套目录更新时一起重建。
- 仅从 common、modeling 的真实列表菜单进入，逐层匹配直接父子关系。用 maya_menu_catalog.MAYA_SHELF_ROWS 恢复转换前的原始行 ID，同时核对登记父级、正文命令、顶栏实际分发字段和可执行选项。顶栏可有附加功能，不能少掉对应热盒的可执行行。灰项及分隔符不提供匹配依据。
- 目录至少有一项可证实的动作。命令改名、合并、迁移、专有分发、无原始登记的扩展等不能凭标签或相似命令推断。对应失败时仍独立处理同层其他目录以及能沿原路径定位的子目录。动态快速集和工作区沿用原路径。内部标记环、视窗区和工具环不参与。
- 只读一次目录，不导入窗口或 bpy，不添加菜单内容，不执行命令。原窗口来源、可用性、松键和打开权限由热盒与浮窗宿主继续负责。

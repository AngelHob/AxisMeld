# 窗口菜单与热盒补齐工作区预设

右上角已有七个 AxisMeld 工作区预设。窗口菜单的 UV Editing 仍为灰项，热盒的动态布局只有五项。沿用原 UV Editing 行及独立选项格，在动画之后加 AxisMeld 的 FX 布局。FX 沿用几何节点和电子表格预设，不借用 Bifrost Fluids、MASH 或其他插件的行。保留原始参考树。

顶栏和热盒共用 WORKSPACE_ROWS 的 PRESET 目标 UV 与 FX，沿用当前窗口归属、已打开实例、个人副本判定和延迟切换。与右上角相同，勾选只表示当前窗口正在使用对应内建实例。“其他工作区与管理”不重复列出已上移的预设。F2 到 F6 仍只切换菜单集。

Maya 2026 scripts/startup/buildViewMenu.mel 与 scripts/others/workspaceHelperProcs.mel 中，导入可选多个布局 JSON 并处理同名覆盖，删除是确认后删除当前工作区布局。AxisMeld 个人快照配置没有同义导入器，删除个人快照也不会删除工程布局。两项保留灰色，原有个人快照确认删除、重置保留旧页、另存和布局锁原样保留。

集中验收时从顶栏进入 UV 编辑、热盒切特效、再由右上角回到原页。核对同窗复用、预设勾选、个人副本不误勾、Bifrost 灰项及既有管理入口。热盒原生白名单需同步加入 workspace.uv_editing 与 workspace.fx。

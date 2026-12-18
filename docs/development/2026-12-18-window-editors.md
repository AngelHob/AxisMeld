# 热盒 Windows 独立编辑器

本机 Maya 2026 defaultRunTimeCommands.mel 第 6150–6155、6762–6767 行的 GraphEditor 与 DopeSheetEditor 使用 tearOffRestorePanel，第 6956–6959 行 OutlinerWindow 创建或恢复 Outliner。AxisMeld 主菜单已有独立新窗口动作。热盒对应三行明确标出“新窗口”，重复执行沿用主菜单开新窗的行为，不搜索或改写用户原窗口。Trax、Script Editor 等同名近似项不接。

仅限 editor.outliner、editor.graph 与 editor.dopesheet。精确核对热盒行和来源命令，不将开窗动作加入主菜单页签映射，不开放任意编辑器参数。新窗复用 menubar_actions 的窗口数量、独立屏幕、单区域检查和失败清理。与 Panels 只共享释放后复核身份的时序，不调用就地换区，不因布局锁而解锁或调整原布局。非热盒模态、来源切换或超时均不继续。

switch11 在隔离窗口中通过热盒划到大纲视图，曲线图和摄影表经同一热盒命令调度在布局锁定时打开。编辑器类型分别为 OUTLINER、FCURVES 和 DOPESHEET，关闭后保留原屏幕、原编辑区、原视窗和视图矩阵，未留下模态状态。每次请求打开新窗口，不复用已经打开的窗口。

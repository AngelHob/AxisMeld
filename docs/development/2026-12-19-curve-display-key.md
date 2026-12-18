# 当前 3D 视窗 Alt+1 切换曲线

Maya 2026 scripts/startup/hotkeySetup.mel 的 NameComToggle_NurbsCurvesOption 经 namedCommandSetup.mel 和 defaultRunTimeCommands.mel 的 ToggleNurbsCurvesOptionCmd 到 createModelPanelMenu.mel 的 toggleNurbsCurvesOption。原面板显示键设计因缺少对应过滤而保留 Alt+1。现已接入 display.viewport_curve，沿用 Show → Viewport 展示的实际范围，切换当前视窗 Curve 对象（包括 NURBS、贝塞尔、多段线），不动毛发、曲面、独显成员、选择锁或其他视窗。

复用 Alt+2 的 M3 分发和默认键冲突让位规则。只声明主键区 Alt+1，模式按现有 ALL 分发到 Object Mode、Mesh、Curve、Lattice。Blender 默认集合数字模板在 Outliner，Alt+1 细分在 Sculpt，均不接入。保留原 1、Ctrl+1、Alt+2、Alt+5、个人改键和禁用。Alt+4 的 Maya 图像平面独立过滤未对应，不用 Empty 全类型开关代替。

待验。真实视窗按两次 Alt+1，与 Show 菜单的状态及曲线显示同步，另一视区不变。Ctrl+1、Alt+2 和雕刻、文本保持原行为。旧个人层已占 Alt+1 时新默认让位，释放后恢复，显式禁用仍然有效。按要求所有验证后置。

# R580 移动工具吸附子环与状态行同步

保留 W＋左键进入 Snap 后的三个方向和已有共享设置。在 tools.move.snap_menu 的末尾加分隔线和三条带 Current View 前缀的复选行。tool_snap.view_grid、tool_snap.view_curve、tool_snap.view_vertex 分别对应当前 SpaceView3D.axismeld_snap_target 的 GRID、CURVE、VERTEX，再选相同目标写 OFF。始终从来源视区取值，不按顶栏回退视区重定向。复用状态行刷新入口，使当前窗口的工具栏及时重绘。

只在 Maya 布局与键图的三维视区 WINDOW 中，物体或网格编辑模式可用。视区未提供该属性时保留禁用行并说明原因。视区目标独立于共享 ToolSettings，允许原有组合目标；关闭覆盖即沿用原设置。临时按键优先级、Live 和实际变换执行继续由原生逻辑处理。

tool_actions 已按 tool_snap.COMMANDS 汇总并由 hotbox_runtime 统一读取状态、提示和执行。无需新操作器、按键或注册模块。集成时随原产品流程更新原生工具命令白名单。

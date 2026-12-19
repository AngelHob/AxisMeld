# EP 与圆弧的临时落点撤回

Maya 2026 defaultRunTimeCommands.mel 3820–3844 分别启动 curveCVToolScript 与 curveEPToolScript，3874–3900 定义圆弧工具。AxisMeld 的 CV 和贝塞尔共用原生曲线编辑笔，落点可能已经写入现有样条，保持原生撤销。EP、两点弧和三点弧共用 curve_axismeld_arc.cc，确认前点列只存在于 CurveStroke。原 Backspace 分支未过滤修饰键、长按重复和拖柄，也不处理 Delete 或 Ctrl+Z。

遵循创建多边形的临时回退约定，仅在 stroke_modal 收到裸 Backspace、裸 Delete 或单独 Ctrl+Z 的按下事件时退一步。既有 WM 工具交接和用户模态映射优先，不注册键位。忽略重复事件、空点列、键前缀及正在调整旧点或圆心时的撤点，以免误删另一端点。复用删除末点后重置悬停、翻边和圆心偏移的代码。退空不退出，下一次落点沿用现有首点视平面初始化。

Enter 和 Q/W/E/R 仍以现有插值和圆弧有效性决定提交，不计悬停。Esc 只放弃新轮廓，不分派场景撤销。待验覆盖三种工具、长按、拖旧点、退空后改变视向、退至点数不足再切工具和确认后的单次撤销。

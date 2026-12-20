# R592 · 多切割首点、状态行与切片吸附

参考 [Maya Multi-Cut 快捷键](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Modeling/files/GUID-21E402B5-1ABF-4DD3-A9CE-8B7957F6DF2B.htm) 对按住 X 或 V 放点的定义，以及 [Multi-Cut 设置](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-B038B745-267E-4EDF-8201-EED826DC6837)。原生 Blender Knife 已提供边、点、面查询和轴约束。延用现有拾取和临时按键栈，不新增相互重叠的键图。

- 只在 Maya 视窗的默认多切割工具接入。空闲预览和首次按下左键共用目标初始化。允许状态行的栅格或顶点作为常驻目标，X、V 临时覆盖，释放恢复。曲线和投影中心不替换切割点。
- 保留轻点 X、V 的原生轴与深度操作，保留自定义映射和数字表达式。Ctrl 插环、Shift 分段、已约束的线和脚本投影继续原路径。
- 从空白拖进切片时，一次移交目标和当前按键。保留真实鼠标按下坐标，切片两端都使用已有切片拾取，不更改用户场景吸附开关。
- MB-17 / D-07 待统一验证，覆盖首点前后按住、短敲、交叠释放、穿透遮挡、切片、插环、定制键图和非 Maya 布局。

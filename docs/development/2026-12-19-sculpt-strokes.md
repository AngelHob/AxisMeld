# 雕刻 Draw 的喷洒、重复和锚定笔触

Maya 2026 的 scripts/startup/defaultRunTimeCommands.mel 10580–10624 通过 setMeshSculptTool 切换 Spray、Repeat、Imprint，方格还打开工具设置。按 [Autodesk Sculpting Tools](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-820F611F-3380-4D33-AC69-EEC62A59109B.htm) 的落点语义适配。Maya 自带的印章图像不会随本命令加载，Blender 保留用户已有纹理、压力配置和强度，无纹理时只有 Draw 笔尖效果。

- 喷洒采用 SPACE，间距为直径的 25%，相对大小抖动 1。AIRBRUSH 按住持续施加，无法单凭该模式得到随机位置。
- 重复采用 SPACE，间距为直径的 120%，抖动为零。现有压力、视距或场景间距设置仍会影响图案。
- 压印采用 ANCHORED，默认从中心向外拖动确定大小和角度。可在方格启用两端之间定位。DRAG_DOT 主要改变单个落点位置，不能代替锚定缩放。

原生依据为 rna_brush.cc 的 sculpt_stroke_method_items、jitter_unit、spacing 与 use_edge_to_edge，以及 paint_stroke.cc 的锚定半径和 paint_stroke_use_jitter。仅限已有雕刻上下文中确实处于活动状态的 Essentials Draw，沿用 sculpt_brushes.active 的完整引用判定。不会自动激活工具、加载笔刷或创建 ID。正文确认预设，方格可改参数，两种入口均能选择恢复。它们修改使用该笔刷的所有视图，不启动笔划，不改网格或系统偏好。

使用原生 RNA 操作会标记笔刷存在未保存的变化，恢复参数也无法重置只读脏标志。本模块不调用资产写入，不用全局几何撤销。记录本轮前的笔触参数，连续应用可恢复至最初值。仅写相异项。按笔刷 UID 和运行时身份记录，打开新文件清空。外部更改受管参数时失效，恢复不覆盖外部更改。弹窗前后比对命令、视图、目标与原始值。失败只回滚本次写过的字段。

待 R3 的 sculpt_strokes 场景核对两份原行、取消、参数、跨工具恢复、过期保护与几何不变。实际落笔图案取决于纹理、对象密度及绘图设备，脚本仅检查笔触设置。

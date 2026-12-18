# Curves → Bézier Curves → Tangent Options → Even Anchor Tangents

Maya 2026 本机 defaultRunTimeCommands.mel:8125–8129 使用 bezierAnchorState -ev 1。[切线选项说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-3CA09C8F-6D4C-459F-8123-EE435D3B8413.htm) 将选中柄的长度应用给同一锚点的对侧柄。[状态命令](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/bezierAnchorState.html) 另有独立的平滑标记。此入口只做一次局部等长，后续拖动使用原生 Blender 手柄约束，不设置持续联动。

Blender 的 ALIGNED 约束保留长度比，重新计算手柄会调整方向，Curve Pen 的联动会反射方向。Python 的 handle_left/right 写入还会经 rna_Curve_update_points 重算整条样条。[Bézier Utilities](https://github.com/Shriinivas/blenderbezierutils) 为 GPL-3.0 整套编辑工具，未确认可单独复用且不触发行级重算的实现。直接在编辑器调用现有 dist_ensure_v3_v3fl，保留内核、不导入外部脚本。

入口 curve.even_anchor_tangents → curve.axismeld_even_tangents，沿用原槽位 BezierSetAnchorEven。仅支持单个本地可编辑、非共享、无形态键或动画的旧式 Bézier 编辑物体。只选一个可见锚点的一侧柄，不选中心。拒绝开放端点、隐藏选择、关闭手柄显示、零长柄、混合类型或多选。双 FREE 保留原来夹角，双 ALIGNED 仅当已有方向反向共线且缩放后保持时可用。候选在临时坐标上确认长度和单位方向误差不超过 1e-5 再写一次对侧坐标。其他点、锚点、选侧、手柄类型、选择及活动点均不变。无变化取消，单步撤销，不进最近重放。

model22 在隔离窗口验证双自由柄和双对齐柄。选右柄 (3, 4, 0) 后左自由柄由 (0, -2, 0) 变为 (0, -5, 0)。选左对齐柄 (-2, 0, 0) 后右柄由 (1, 0, 0) 变为 (2, 0, 0)。其他坐标不变，撤销恢复原值。两柄同时选中或已经等长时禁用。Maya 中文名按 m_ModEditCurvesMenu.kBezierSetAnchorEven 使用“平坦锚点切线”，提示说明是等长操作。

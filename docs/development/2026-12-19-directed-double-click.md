# Shift＋双击定向选择

[点循环](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-C8C48B82-85C3-427E-8CE5-E99942FACE0D)、[边循环](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-EB713BC6-3402-4BE6-8475-BB9FF53439AA)、[并排边](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-814BADD4-9D5A-4B01-ACB1-CBAD8D1026E4.htm)与[面循环](https://help.autodesk.com/cloudhelp/2023/ENU/Maya-Modeling/files/GUID-5F653F7D-DF69-4277-A423-2BE46DC1A5E8.htm)均以相邻项定方向或非相邻项标记终点。Blender 的 Industry Compatible 已把 Shift＋左键双击交给 mesh.loop_select。原路径按临近的边选完整一圈，不能直接表示已点起点到终点的区间。复用现有键图、操作器和 BMesh 原生邻接，保留普通双击、Ctrl 双击、最短路径、Alt 并排边、脚本与用户改键。

- 只有 AxisMeld 的 Maya 布局与键图、Shift＋双击、扩展选择、单个编辑网格、单组件域、无独显、未使用其它选择约束才尝试定向选择。以第一击后的历史尾两项和当前真实拾取确认两端，拒绝把靠近鼠标的任意边当成点或面。
- 仅对可辨认的四边面拓扑规划。点、边、面相邻沿两侧扩到自然终点；同面相对边走并排方向。非相邻选择同一路径间的短段，保留不相关的选择。遇到分支、绕角、隐藏、等长歧义或无法确认起点不猜路径。按原有默认选择路径回退的情况见[起点处理](2026-12-19-double-anchor.md)和[方向规划](2026-12-19-directed-span.md)。
- 单独保留原生 Ctrl 减选，因为第一击可能移除目标或历史。保留工具原有选取和 Blender 撤销行为，第一击仍由 Blender 自身处理。扩展只在路径完整后落到选区，激活终点并发出原选择通知，不修改顶点、拓扑和材质槽。
- 在原操作器中标记本次定向选择，禁止用普通循环边的索引或分隔设置重做该次手势。原生的其它双击仍有原有最后操作设置。

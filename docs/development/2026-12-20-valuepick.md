# 通道盒数值字段选择

[Autodesk Maya 2026 多字段输入](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-6F862011-4578-40A0-9902-786CA2A44AE5.htm) 的字段选择与通道名高亮分离。Blender 原生数值框已有 Ctrl 文本输入和普通多行调整。仅在 3D 侧栏物体模式、当前活动物体、有 axismeld_channel 及专用 value 标记的变换数值框，Shift 左键点选或纵拖选连续范围，Ctrl+Shift 增减。保留普通左拖后加 Shift 的精调、Ctrl 输入、Alt 单改、双击、文本内选字、右键及标签手势。

复用通道标签的 WAIT_RELEASE、纵移阈值、真实区域裁切命中与起始掩码回算。按下记录 axismeld_value_row（0–9）、axismeld_value_mask（0–1023）及 axismeld_value_stamp（对象、选择、视图与字段选择签名）。仅同块同源数字框可作为终点，按下处与松开处重新命中。Esc、右键、失焦、修饰变化或来源失效放弃。channel_drag_selection 可为绘制侧返回范围预览，不借用标签高亮或数值编辑状态。

数值按钮始终取消自身应用，故不写数据或自动插帧。有效松开只排队 AXISMELD_OT_value_pick 的 ExecDefault，传 stamp、row、range_end（点按 -1）、ctrl、shift。执行侧负责再次核对签名，按当前可见且可选字段过滤范围，更新独立选区。按钮不持有跨事件的目标指针。

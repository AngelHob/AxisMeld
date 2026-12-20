# R591 多切割普通落点的 X / V

参考 [Maya 多切割快捷操作](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Modeling/files/GUID-21E402B5-1ABF-4DD3-A9CE-8B7957F6DF2B.htm)。Industry Compatible 沿用 blender_default.py 中 Knife 的普通 LEFTMOUSE PRESS，wait_for_input=False。AxisMeld 在非模态建模键图中过滤保留键 X/C/V/J，工具级另加 Ctrl 插环及 Shift 拖切片。wm_event_system.cc 的事件匹配只在 KMI 指定 keymodifier 时检查该值，默认左键已经允许携带按住的 X 或 V。无需新增键项、重排或删除映射。

原生端在默认工具普通首击、Maya 修饰键生效时从 event->keymodifier 取得预先按住的键。运行中的 Knife Tool Modal Map 将 X PRESS、V PRESS 映射为轴向与深度，按下映射后可从 prev_type、prev_val 识别实际键，松开时由原生端区分临时吸附和短敲。Ctrl、Shift 入口、切片及其它工具不接管。

设置面板沿用原 Maya 展开区，只有网格编辑、原样 Knife 工具和模态图、Maya 切割修饰键开启且未发现相关覆盖时提示普通切割的两种按法。只读取相关有效键图，不改 keymap.py 或用户设置。

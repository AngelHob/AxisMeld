# 交互放置的中心与比例修饰键

[Maya 多边形交互创建](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-6D21314A-54AD-41D4-AFC0-AAED13CD50A6.htm)在立方体和平面上以 Ctrl 从中心展开。Blender 默认 View3D Placement Modal 以 Alt 切中心、Ctrl 反转吸附，Shift 等比。AxisMeld 的新菜单手势仅在这两种多边形、Maya 布局、默认放置键图和默认吸附键图下交换 Ctrl 与 Alt 的作用。新建操作可按 Ctrl 从中心拉矩形，Alt 仍能临时反转吸附，Shift 保持等比。普通 Blender 工具、其它基本体和用户改过的键图保持原分配。

中心和比例在首次左键按下时读实际修饰键，避免等待期间已按住 Ctrl 或 Shift 却被初始化清除。拖动中按下和松开按已有模态映射切换。状态栏用实际对应的键位提示，光标只在当前放置会话解释 Ctrl 与 Alt。与按住 X/V/C 的临时目标并存，松开后回到场景吸附开关。切工具、取消、连续创建都不改用户键图、场景或常驻放置偏好。空白处右键“完成工具”的说明改为按有效预览确认，覆盖一次拖完的形状。

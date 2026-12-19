# 视窗预览曝光与伽马的三档拖动

[Maya 2026 预览说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Rendering/files/GUID-0057E171-A622-444C-8CF8-F2FE70413BE2.htm) 指定 Ctrl 与左、中、右键横拖分别作小、中、大步调整，未规定具体增量。本实现每个逻辑像素分别取 0.001、0.01、0.1，向右增加。按下时锁定档位，先松 Ctrl 仍由原鼠标键结束。未超过水平拖动阈值不提交。Esc 或窗口失焦恢复原值。

在 interface_handlers.cc 的 do_button 内限定当前 Maya 布局的三维视图 HEADER 或 TOOL_HEADER，必须为本视区 SpaceView3D 的 axismeld_preview_exposure 或 axismeld_preview_gamma 数值框。原生禁用判断优先。仅精确 Ctrl 加鼠标按下开始，原输入、普通点击、其他组合及其他字段不变。此时独占原生 NUM_EDITING 生命周期，避免 Ctrl 吸附、多字段拖动、标题栏平移、右键菜单及释放后重复操作。使用原生拖动阈值、按钮范围、交互刷新和退出回退，不另设监听或写工程。曝光范围与伽马范围由 RNA 设置。光标连续拖动按原生偏好，期间只提示 Esc 取消，避免提示 Ctrl 吸附。

待验两控件三档、垂直拖动、取消、越界折返、不同缩放、先松 Ctrl、普通输入及相邻原生按钮。

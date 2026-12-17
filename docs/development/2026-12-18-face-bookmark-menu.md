# M78 · 单网格面书签的视窗菜单

M60、M66、M71 已覆盖直接回选、生命周期与多书签范围。本项仅验证真实菜单路径、可点击性、标记重绘、打开保存弹窗及取消。使用英文 Maya 布局的 3D 视窗 TOOL_HEADER 中的 Show，区别于工作区顶部的 Display。

1. 在全新输出目录用私有桌面和隔离配置启动一次离线候选。只有子进程设置 AXISMELD_TEST_ISOLATE_COMPONENTS=1。复用 M42 seed、configure、state，创建后面和侧面组成的 Amber Patch，前面和侧面组成的 Cobalt Wing，保持后面选中。
2. 使用窗口截图、BLF 字形和菜单背景分割定位 Show → Isolate Select → Bookmarks。只用 window.event_simulate 点击和悬停，不执行书签操作器、不注入菜单内容、不调用系统输入。每层保留 PNG 和命中文字得分。
3. 从普通视图依次点 Amber、Cobalt，每次重开菜单，核对面范围和令牌。着重比较同一菜单中两行文字左侧的实际图标，要求首轮两行同类、单勾仅第一行变化、双勾时两行均为变化后的样式。保留完整截图供独立复核。另核对网格、选择、隐藏、历史及面书签原文。
4. 双勾菜单中点击 Bookmark Current Objects，识别弹窗与 Cancel，按 Esc 放弃。重新打开菜单验证勾选及双目录内容不变。仅测取消，不覆盖确认、齿轮、撤销、中文翻译或范围绘制质量。定位或标记识别失败时留存现场，不允许直接调用作为兜底。

```powershell
$b = 'D:/source/AxisMeld-build'
$t = 'D:/source/AxisMeld-phase0/tests/python'
python -I -B "$b/face-bookmark-menu-20261218/stage/tests/python/axismeld_face_bookmark_menu.py" --blender $exe --output "$b/face-bookmark-menu-20261218/menu01" --fixtures $t --helpers $t
```

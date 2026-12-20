# 2026-12-20 左键起框后按 Alt 平移

只在 Maya 布局、AxisMeld_Maya_2026 键位、三维视图主区的 VIEW3D_OT_select_box 使用。普通框选从左键按下或拖动取得资格，等待十字框从 GESTURE_MODAL_BEGIN 映射前的 prev_type 与 prev_val 取得。起框已有 Alt、其他按键起框、用户在 Gesture Box 显式绑定 Alt 键或 Alt 加左键的情况沿用原行为。先按 Alt 的导航仍由原键图决定。

资格仅限当前 wmGesture，不写偏好和操作器参数。原生 WM 先匹配模态键图，可能把键事件改成 EVT_MODAL_MAP。无需拦截或补发 Alt 按键，直接用每次 MOUSEMOVE 的 KM_ALT 与原生 move 并集进入既有矩形平移分支。Space 等设置继续管理自己的 move，松 Alt 后未持有其他平移操作即恢复拉框。

等待型手势以左键释放确定选择增减。原生 Shift 左键释放匹配 DESELECT，加 Alt 后会落到宽匹配 SELECT。因此持 Alt 松左键时沿用起框时 gesture_box_release_action 查到的有效选择或减选绑定。直接起框沿用原操作参数。原确认、取消、跨工具交接、撤销和手势释放不变，其他操作器、拖选线与套索不参与。

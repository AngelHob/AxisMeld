# 套索工具设置 · 闭合预览

Maya 2026 的 selectToolOptionsPopup.mel 提供选择工具切换，lassoProperties.mel 和 lassoValues.mel 通过 lassoContext 的 drawClosed 控制拖动时的轮廓。AxisMeld 已在 Q 菜单切换框选、套索与刷选，keymap.py 已支持框选和套索的 Shift 切换、Ctrl+Shift 相加以及工具模式的相交，另有独立深度选项。只补当前缺少的套索预览开关，不重复这些入口。

在 3D 视图的原生套索工具设置中，使用 view3d.select_lasso 的隐藏布尔属性 axismeld_closed_preview，默认开启。仅 Maya 预设和布局的物体模式、网格编辑模式显示和采用该选项。借用原生工作区工具属性，不增加全局配置、键位或常驻按钮。关闭时拖动只显示开放虚线，最后一点不连回第一点，也不绘制填充。松手时仍以闭合区域选择。

沿用 WM_gesture_lasso_invoke 和现有模态处理。只在新手势上记一个绘制标记，保持 WM_GESTURE_LASSO 类型、原始轨迹、平滑控制、撤销和工具交接有效性判据。原生 Blender 布局及其他编辑器不采用此设置。无独立的新选择操作，不承诺替换其他工具键图上未传入套索设置的调用。

后续关注同一轨迹两种预览的最终选区一致性、物体和网格的修饰键、切换工作区后的默认显示及短轨迹取消。开发阶段不执行验证。

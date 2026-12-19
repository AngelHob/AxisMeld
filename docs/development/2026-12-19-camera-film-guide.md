# 画幅适配参考框（仅预览）

Maya 2026 本机 others/buildCameraToggleMenu.mel 143–210 分别操作 displayFieldChart、displayFilmOrigin、displayFilmPivot 和 filmFit。R20 已把前两行明确改名为相机共享的三分构图线和中心十字线。本次不改变它们。Blender 没有对应的独立胶片旋转枢轴，Film Pivot 仍禁用。相机 sensor_fit 改变取景，不用它模拟临时视窗开关。[GitHub Aspect Ratio](https://github.com/Dream-Pixels-Forge/Aspect-Ratio) 说明列出 GPL-3、比例预设、分辨率修改和辅助线，与本项目只读限制不同，不复制插件或依赖。

依据 [Maya 2026 Camera Settings](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-C092B9DA-C523-4566-9209-ACCBFAEE8285)，只复用四项的几何关系。设 Blender 原生传感器框为 W×H，输出宽高比 r 含像素比例，等宽框 W×W/r，等高框 H*r×H。内接取较小框，外接取较大框。与原生 drawviewborder 共用传感器范围（自动模式按正方形）、画框中心、滚转翻转和缩放。按原生整数边框取整，等比例时可重合。参考用青色虚线，保留原相机边框和锁定警告，模拟不真正改变输出。

沿用热盒 Camera Settings 原四个固定行和主视图相机显示组，标明仅预览，重选关闭。仅 Maya 预设与布局、透视相机视图、叠加与相机辅助线均开启时绘制。不要求写相机，无场景、取景、焦距、分辨率、渲染、拍屏或快捷键改动。同一视区四格共享，条件不满足时挂起。状态跟随视区，切相机后按当前相机重新计算，不保存旧坐标。

主线提供 View3D_Runtime::axismeld_view_options 及 V3D_AXIS_FILM_FIT_MASK (0x70)、V3D_AXIS_FILM_FIT_SHIFT (4)。RNA 属性 axismeld_film_fit_preview 为 0 关闭、1 内接、2 等宽、3 等高、4 外接，其他位保留。仅在交互绘制的 view3d_draw_border 中传给 drawviewborder。

待手验：双视区同相机；横竖画幅、非方像素、相等比例、自动传感器；翻转、滚转、换相机；关闭与切换；检查原始相机参数、拍屏和渲染不变。

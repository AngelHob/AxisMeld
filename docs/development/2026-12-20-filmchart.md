# 相机画框中的场格与光轴参考

依据 [Maya 2026 Camera Settings](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-C092B9DA-C523-4566-9209-ACCBFAEE8285.htm) 的传统动画场格定义，在 view3d_draw.cc 的 drawviewborder 上叠加两个独立的本视区辅助标记。沿用 Film Fit 主窗、Maya 键位和工作区限制，要求相机视图、叠加与相机辅助线。仅透视和正交相机，排除多视图输出，画框无效时跳过。与 Film Fit 参考框、传感器框及局部渲染裁切框无依赖。

- Field Chart 按现有 BKE_camera_view_border 的全幅输出矩形，以中心为基准画 1/12 至 11/12 的等差框，原分辨率框即第 12 框，不重复覆盖。数字在两级框线之间，使用当前字号、屏幕可见区及画框步距限制。文字关闭时隐藏数字。先还原 GPU 矩阵，再按原生旋转及水平翻转变换数字锚点，字形保持正读。
- Film Origin 以 BKE_camera_view_border 的 no_shift=true 计算。此参数只清相机成像平面的移轴，保留原视口投影面中的移轴和推拉、平移。对称成像平面的中心即光轴与成像平面交点映射到当前视区的位置。允许位于实际画框外，不钳回框中央。用小圆十字区别于构图中心线。
- 只读当前 View3D.runtime.axismeld_field_guides，保留原始相机、视图矩阵、场景、渲染及保存数据；关闭时不增加取景计算或图形提交。

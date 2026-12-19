# 2026-12-19 当前视区变换操纵器大小

Maya 2026 的 [快捷键参考](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-30CACC9D-8FBE-4B85-8A8F-C5ADF32DDD4E) 与本机 scripts/startup/hotkeySetup.mel 第 418–420 行、namedCommandSetup.mel 第 1122–1127 行给出 IncreaseManipulatorSize（=、+）和 DecreaseManipulatorSize（-）。

只在 Maya 键位与常规 Maya 布局中，对当前 SpaceView3D 的移动、旋转、缩放和通用变换工具生效。快捷键只在 3D 窗口且工具操纵器允许显示时可用。运行期倍率默认 1，零初始化也解释为 1。四步加倍或减半，范围 0.5–2，反向逐档回到原值，RNA 可直接设 1 恢复。到极限时不继续调整。无首选项、工程、撤销栈或工具切换写入。

wm_gizmo_map.cc 在 draw_prepare 后调用 wm_gizmo_update。wm_gizmo.cc 的 wm_gizmo_calculate_scale 将 scale_basis 与 U.gizmo_size、DPI、投影像素尺寸组合成 scale_final，绘制与 draw_select 都沿用同一矩阵。仅在 transform_gizmo_3d.cc 的工具组调整 scale_basis，保持中心 0.2、外环 1.2 与其他轴 1 的原生比例，保留原有线宽与像素命中容差。拖动沿用起拖倍率，缩放中心仍随交互缩放，结束后按该倍率还原。上下文常驻组与其他 Gizmo 不接入。

后续分别验收双窗、切换布局和工具、中心及外环命中、拖动/取消、上下限与原生键位。此次仅开发。

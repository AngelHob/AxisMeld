# View → Camera Settings · 视图分辨率框与辅助线

基线 8b259c421b2。Maya 2026 others/buildCameraToggleMenu.mel 第 120–130 行的 No Gate / Resolution Gate 改写摄影机的 displayFilmGate、displayResolution 和 overscan。Blender 没有同一组独立显示选项。沿用现有 Film Gate 传感器轮廓、Gate Mask 门遮罩与安全框的边界，不更改镜头、传感器适配、缩放、相机数据、渲染边界或输出设置。

热盒原位两行明确改为“隐藏分辨率框和相机辅助线”和“显示分辨率框和相机辅助线”。使用 rna_space.cc 的 View3DOverlay.show_camera_guides，按原生开关单选，不反转重复点击。只在活动三维视图的真实相机画面且总叠加已开启时操作，兼容局部摄影机。逻辑以 SpaceView3D 为单位，四分区共享，独立视图不受影响。

view3d_draw.cc 的 drawviewborder 在门遮罩之后判断辅助线位；隐藏时遮罩及其轮廓可见，随后绘制的分辨率虚线、构图线、安全框、传感器和相机名一起隐藏。逐项设置不变。现有 Film Gate 和安全框在辅助线关闭时按原规则禁用，Gate Mask 仍可独立切换。相机锁定或启用渲染区域时禁止主动隐藏警示线，始终允许在总叠加开启时重新显示。不会自动开启其它开关，也不替代已有镜头数据操作。若用户在关闭辅助线后自行锁相机或设置裁剪，遵循 Blender 现有显示规则，不做后台干预。

保留固定 ID、父菜单及无子项校验。后置 R3 用例核对两行单选、重复点击、共享相机不变、关闭及恢复时的单项条件、锁定和渲染区保护、普通自由视图拒绝。

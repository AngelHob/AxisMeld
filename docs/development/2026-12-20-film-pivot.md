# 构图辅助中的胶片轴心

2026-12-20 · R358–361 · RET-02 / BI-H01

[Maya Camera Attribute Editor](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-C3EBB008-7DBE-4B9D-B9AC-1DA974CEFE15.htm) 区分胶片原点、胶片滚转轴心与输出门。Blender 的相机视图滚转绕视区中心进行，见 BKE_camera_view_border 与 drawviewborder。镜头移轴、视区平移后画框中心、光轴、滚转轴心可能各不相同。

相机设置菜单和空格热盒共用 Film Pivot 原行。可选视图按钮使用新的独立槽位 33，复用扩展位，旧工作区和默认按钮不变。显示原生固定滚转轴心，不写相机、不新增旋转变换。区域图、胶片原点、共享相机三分线与画框中心仍各自独立。仅绘制面板支持的透视和正交相机，遵循叠加及相机辅助线开关。

集中待验平移、移轴、滚转、翻转、分屏、旧按钮配置、同时显示及热盒操作。

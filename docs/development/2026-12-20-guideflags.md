# 视图内的动画区域图和光轴参考点

参照 [Maya Camera Settings](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-C092B9DA-C523-4566-9209-ACCBFAEE8285.htm)，仅提供当前 SpaceView3D 的两个独立辅助线开关。12 档区域图和光轴参考点默认均关闭，四分视图同属一个 SpaceView3D，显示条件由绘制层决定。

Film Fit 的 axismeld_view_options 已用满，新增 View3D_Runtime.axismeld_field_guides 字节，分别用第 0、1 位。复用 space_view3d.cc 已有的视图区复制、读取与写出时运行时清零路径。两个隐藏 RNA 布尔属性均不可动画，跳过保存，不更新依赖图，不增加撤销操作。更新回调只重绘拥有该空间的活动区域，不广播所有视图刷新。不写相机、场景或用户设置，不改 Film Fit。菜单与绘制单独接入。

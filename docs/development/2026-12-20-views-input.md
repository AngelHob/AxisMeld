# 透视和正交切换的来源与范围

Maya 2026 使用 CameraModeToggle。12 月 18 日的 panel-view 与 view-projection-key 将 AxisMeld 的 view.persportho 限定为单个未锁定的自由视图。热盒和 Alt+P 已走这条路径。当前紧凑相机设置和下方按钮却直接执行 Blender view3d.view_persportho。view3d_edit.cc 会把相机画面切为正交并清除 RV3D_WAS_CAMOB，view3d_context.cc 还可能在四视图中另寻可旋转的分区。

上方相机设置沿用 _view_command 及现有勾选。下方按钮复用来源令牌、菜单命令和提示，只接受当前区域，不回退到其它三维区。两者执行时由 menubar_runtime 重新找到原 WINDOW 并调用已有视图命令。原生投影算法、场景相机、局部相机、快捷键和热盒不改。不向按钮行增加控件。

进入和退出相机仍使用相邻相机图标或相机设置的原生 Active Camera。紧凑菜单“更多视图选项”在四视图保留显式 Blender 投影入口，仅唯一可旋转分区且其处于自由视图时开放，避免默认将相机切走或猜测另一个目标。其它 Blender 原生菜单与导航控件保留。

后置关注单视图勾选与回切、双视图独立、局部摄影机与场景摄影机退出、原视区失效、锁定与四分区原生入口。

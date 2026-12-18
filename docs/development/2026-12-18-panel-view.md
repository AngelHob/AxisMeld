# 热盒当前面板的视图操作

基线 67f3e4a300c。只绑定已有菜单行，不改键位、相机数据、动画或渲染设置。

- 预设书签的透视、前、上、右、左、后、下复用 adapter.VIEW_ACTIONS 与 view3d.axismeld_view，包括既有四视图、透视记忆及受限视图规则。右视图用 view.side。不触碰 4/5 着色命令。[Maya viewSet](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/viewSet.html) 将命名视角与沿轴观察分开。沿轴的观察方向、相机所在侧和项目轴转换未实测，不猜测正负号。
- Select Camera 只适用于物体模式的实际相机画面。核对视口本地相机或场景相机与画面一致，视图层中可选且可见，再复用 selection.active_camera。普通自由视图保留原 Active Camera 入口。执行前重新检查，避免 object.select_camera 先清空选择后才发现目标不可选。
- Perspective/Orthographic 只在单个未锁自由视图调用 view3d.view_persportho，正交勾选沿用项目视窗工具栏。拒绝相机画面、锁定和四分屏，避免退出相机或将操作转给另一象限。与 Maya CameraModeToggle 的区别是当前视图投影发生变化，场景相机投影不变。
- Maya 2026 defaultRunTimeCommands.mel 的相机锁操作针对变换。Blender lock_camera 是导航跟随，不能替代。camera_to_view 移动当前相机，camera_add 默认按视图旋转但没有复制视锥。[Viewfinder Legacy](https://github.com/BlenderBoi/Viewfinder_Legacy) 的说明另含时间线标记绑定，未引入。锁定和创建保持灰项。

switch03 以不同的本地摄影机和场景摄影机验证禁选拒绝和选择当前摄影机，场景摄影机及矩阵保持原样。验证透视转正交、右视图和摄影机视图下投影切换禁用。多视区和四视图联动留到 L03。

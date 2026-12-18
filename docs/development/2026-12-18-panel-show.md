# 当前面板的显示过滤

沿用当前磁盘上的 View 与 Shading 版本。Maya 2026 的 scripts/others/createModelPanelMenu.mel 在 1227、1287、1293 行切换当前 modelEditor 的 nurbsSurfaces、joints、motionTrails，2909–2939 行回读状态。只接 Show → Viewport，保留 Playblast Display。

| 菜单 | Blender 视窗属性 | 作用范围 |
|---|---|---|
| NURBS Surfaces | show_object_viewport_surf | Surface 物体类型，包括其曲线片段。参与原有 All、None 和对象类型预设 |
| Joints | overlay.show_bones | Blender 骨骼叠加，含其显示形状。保留独立的运动轨迹开关 |
| Motion Trails | overlay.show_motion_paths | 只切换已计算的路径，不创建或更新动画缓存 |

依据为 rna_space_api.cc 的物体类型位和 rna_space.cc 的 Show Bones、Motion Paths。后两项勾选表达各自开关，显示仍受叠加总开关及对象可见性限制，不改这些上层状态。Blender Curve 同时覆盖 Bézier、Poly，Empty 包含图像和实例，因此保留 NURBS Curves、Locators、Image Planes 灰项。没有把骨架物体整体过滤冒充骨骼显示。

复用 VIEWPORT_FILTERS、axismeld.viewport_filter、maya_menu_catalog.PATH_BINDINGS 和原生视窗菜单枚举循环。保留原枚举序号与 M3 模式限制。正交格与地板仍用既有 Grid 分流。无需新增按键或持久状态。

固定许可已更新。switch06 在 None 后开启 Surface，Curve 仍关闭。分别切换骨骼和路径，两者互不影响，All 不改变叠加，选择锁和物体隐藏、选择状态保持。多视窗和独显组合留到 L03。

# R12 当前视图的曲线、曲面和网格

Maya 2026 的 createModelPanelMenu.mel 1212–1236 用 checkBoxCategory 把多边形、
NURBS 曲线和曲面等列在 Curves && Surfaces 下。AxisMeld 原有单项对应
SpaceView3D 的 show_object_viewport_curve、show_object_viewport_surf 和
show_object_viewport_mesh。沿用原生对象类型过滤，只联动这三项。界面按实际
范围标为“曲线、曲面和网格”，包含传统曲线物体上的 Bézier 和 Poly，以及
带细分修改器的网格。不改变 CV、控制网等编辑叠加层、毛发曲线或其他类型。

Show → Viewport 原组首行通过 ADAPTED_VIEWPORT_FILTERS 固定匹配
curves_surfaces 的 ID、路径和空 RTC，不触及 Playblast。紧凑视口菜单使用同一
操作和状态，保留单项。复用全显和全隐的全量判断，三项均开启才勾选，
混合与全关时点击全显，全开时点击全隐。不缓存旧组合，不恢复历史过滤。
仅写变化的视区过滤位，保留类型的独立选择权限、场景与其他视窗。
Dimensions 缺同义的独立对象类型，Image Planes 不能借用所有空物体，继续保留。

整合需随 M3 正常派生 display.viewport_geometry 许可。待验 viewport_geometry：
双视区混合起步、连续全显/全隐、单项改回混合、原组状态、其他类型与另一视区不变。

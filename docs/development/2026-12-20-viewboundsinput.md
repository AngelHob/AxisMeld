# R379 视区临时包围盒与鼠标命中

本轮限物体模式的原生编辑器和 WM。直接 Base 的射线、最近面和投影统一由 R374 的 iter_snap_objects 判定。与主线协同将 bounds_active 的第二参改为 sctx->runtime.depsgraph，继续只在直接 Base 调用 bounds_candidate，保留 dupli、原点和无视图调用。该处由主线维护。调用入口不再逐项重判，以免误排同一求值对象的可见实例。

## 现有覆盖

- view3d_axismeld_views.cc 的 together_pick 将 View3D 传入 snap_object_project_ray_ex。源、目标、拖动预览和确认时的两次复射都走该函数。面中心只在有效射线命中后计算。射线没有 ARegion，故共享过滤按 View3D 和依赖图判断，不要求 rv3d。
- view3d_placement.cc 的 Make Live 首击和 view3d_cursor_snap.cc 的光标投影均传视图给 snap_object_project_view3d_ex 或普通入口。物体枢轴复用原生变换，transform_axismeld_pivot.cc 读取坐标用于来源签名，并未做逐点拾取。组件枢轴也走原生投影。
- view3d_axismeld_hotbox.cc 的物体捕获调用 ED_view3d_give_nearest_selectable_base_under_cursor，由 view3d_select.cc 的 GPU 选择缓冲命中。保留盒边有效选择及已有明确选区。直接取面仅在编辑网格态，transform_axismeld.cc 的滑动 BVH 也仅针对编辑网格。均无需物体模式新分支。

## 仍需区分的 Python 路径

repeat_pointer.py 的 _location 直接对活动 Live 求值网格调用 ray_cast。建议在调用点以当前视区和该对象为准，若只绘制盒则返回 None，保留已登记的 Live。不能过滤公共 live_reference 查询，否则会错误回退到网格地平面且改变菜单状态。

parameter_pick.py 的 _visible 用 scene.ray_cast 判断参数点遮挡，未携带 View3D。应由调用端改用带当前视图的原生射线，跳过临时盒后继续考虑后方真实遮挡。不能简单忽略第一次命中。两处均超出本轮原生文件范围，未改动。

编辑器及 WM 未发现额外绕行的物体几何命中，本轮无重复代码补丁。

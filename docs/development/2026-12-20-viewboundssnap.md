# R374 当前视区临时包围盒与吸附

沿用 2026-12-19-viewport-bounds.md 的显示边界。只修改 transform_snap_object.cc，直接使用绘制端共用的 ED_view3d_axismeld_bounds_active(view, scene) 和 ED_view3d_axismeld_bounds_candidate(*obj_eval)。每次遍历使用当前吸附上下文的 View3D 和依赖图输入场景。没有视图时不启用，切换视图无需清空或重建 BVH。

在 iter_snap_objects 的直接 Base 回调分派前过滤，保留原有可见性、目标限制和隔离副本规则。临时只画包围盒的网格不参与最近表面、单次和全深射线、遮挡面或顶边面投影。由射线结果继续的多边形精细吸附也不会取得这类面的索引。仍执行后面的实例分派，实例不走这个过滤。实际显示几何的候选继续调用原回调。

只有屏幕元素投影阶段显式允许吸附原点，使用已有 snap_object_center 完成距离、裁剪和结果登记。曲线专用操作和原始 OB_BOUNDBOX 排除规则照旧。不能将数据指针置空模拟原点，否则网格分支还会尝试编辑网格。包围盒自身不新增顶点、边或表面吸附目标。

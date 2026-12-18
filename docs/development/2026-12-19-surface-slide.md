# 沿原表面滑移（移动中键，最近点）

Maya 2026 本机 scripts/others/setXformConstraint.mel 通过 xformConstraint -type 切换类型，modelingToolkitPluginInitStrings.mel 的 kTransformConstraintSurfaceAnn 明确目标是所选物体自身的表面。manipMoveValues.mel 将 alongNormal 与模式分开。本次只接 W 的最近点滑移，保留 E/R 和沿法线的边界。

SpaceView3D.axismeld_move_surface_slide 是当前视窗的运行时 bit 16，默认为关，和 axismeld_move_edge_slide 互斥。沿用 axismeld.axis_drag 现有入口，仅 Maya 主视区的 W 普通中键，保留已有轴、Make Live 和 Tweak 的优先级。使用原生移动交互、松开确认、Esc/失焦取消与独立一步撤销。受限选择或建树失败取消，不降为自由平移。没有额外键位、用户设置或临时物体。

Blender transform_snap.cc 的 applyFaceProject 依赖屏幕射线。applyFaceNearest 经 snap_object_project_view3d 搜索场景而当前编辑几何会改变。这里在中键按下时取原生编辑网格 looptris，复制世界坐标并用 bke::bvhtree_from_mesh_corner_tris_ex 创建独立 BVH，不引用实时编辑顶点。每次计算使用 transform_snap_object.cc 的 nearest_world_tree 步进语义与 BLI_bvhtree_find_nearest 原生回调，从 td->iloc 重算直至命中最近面点。使用已有逐点投影阶段，刷新完整受影响法线和三角化。临时吸附可影响输入位移，始终由自身表面作最终约束。WM 结束回调释放快照。后续其他求解方式宜复用此快照，分流点为 surface_slide_project_point。

保守限单个可见静态编辑网格，纯点或纯边选择、一个连通面壳、无隐藏和松散几何。排除局部视图、比例编辑、镜像、修改器、形态键、自动合并、退化三角形和不可逆变换。相邻薄壁最近点可能跨越同一壳的折叠，无测地线或防自交保证。不提供 F9 重算或 G 重放此私有手势，以免把冻结表面误作可重用的普通位移。

待验包括弯曲网格及附近遮挡物、不同缩放、原形和拖回原位、多步最近点、数值与吸附交替、取消与失焦、单步撤销重做、两视窗开关、原有沿边和指定轴分流。未编译或实测。

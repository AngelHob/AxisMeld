# R695 骨骼端点球大小（当前视图）

Maya 2026 本机 startup/createPrefWndUI.mel 的 jdsPrefWidget 调用 jointDisplayScale，范围 0.01–5.0，初始倍率 1。其后两项单独调用 jointDisplayScale -ikfk 和 ikHandleDisplayScale。Blender 没有相同分类的两套独立显示元素，不能根据任意骨骼约束或自定义形状判断，后两项保持不可用。

SpaceView3D.axismeld_joint_size 为本视区临时倍率，保存在 View3D_Runtime 尾部并保留 8 字节对齐，清零后等效 1。禁止动画，触发视区重绘。DRWContext 仅在交互视图、原生拾取和深度路径取值，用现成 axismeld_maya_view 处理没有 bContext 的拾取通道，默认倍率不查找窗口。其他布局、离屏拍屏、场景渲染和 XR 沿用原生大小。

Blender 自带 draw_points 把八面体骨骼及编辑态 B-Bone、Wire 的头尾球交给 drw_shgroup_bone_sphere。复用原生 rescale_m4 对该函数局部的世界矩阵副本做均匀缩放，保持平移、根端和尖端的选择 ID、连骨去重规则。填充、线框和 GPU 选择均使用同一结果。原生按中心点进行的框选、套索等不改变。没有额外几何算法或依赖。

不修改骨架、姿态、权重、相机、主题或任何已有显示选择。Stick 使用独立屏幕线段，Envelope 半径参与蒙皮，自定义骨骼形状也有自身变换，三者维持原行为。

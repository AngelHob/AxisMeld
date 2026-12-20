# R394 四边形绘制的落点与表面投影

按 [Maya Quad Draw 落点](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-F149C767-EAA4-4F9B-8EA4-6DBEFC8C6386.htm) 采用显式 Make Live 网格；未登记时按世界网格落点。仅负责几何查询，不提交拓扑或修改选择、模式、变换、游标。与 mesh_conform 的修改器流程分开，此处只读需要贴合的有效表面。

每个事件新建 QuadSurface。调用方跨事件仅保存 identity 与数值，提交前重建比较，失配丢弃旧候选。身份包括窗口、工作区、场景、视层、区域、编辑物体与网格、两侧世界矩阵、视图投影、目标 UID 和拓扑计数。签名不扫描全网格，不负责侦测其它脚本的原位等拓扑改点。只在本次事件短暂持有求值物体，不缓存 Mesh、依赖图或另建 BVH。

先读 axismeld_live_reference 与 axismeld_live_clear.poll 判断登记，再按 live_surface 的可见、未选、静态网格限制复核，最后确认 axismeld_live_object 一致。登记失效或隐藏时构造抛 ValueError，不退回网格；已有目标射线未命中也不回退。局部独显和用户裁剪平面不支持。已经在外部清除的登记由事件间身份变化拦截。

参照 parameter_project 的近裁面和中间深度反投影，借鉴 mesh.create_polygon 的正交平面和裁剪判据。无目标默认世界 XY，正交侧视沿主轴切到 XZ 或 YZ，法线朝观察侧。Live 的 Object.ray_cast 和 closest_point_on_mesh 均在求值目标局部坐标完成，返回编辑物体局部点，法线按逆转置变换。非均匀缩放的最近点沿用目标局部距离。候选拾取只检查本视锥和 Live 首交遮挡，不把编辑笼或其它场景物体当作额外吸附目标。

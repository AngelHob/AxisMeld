# 物体反细分

Maya 2026 contextPolyToolsObjectMM.mel 调用 UnsmoothPolygon 和 performPolyUnsmooth 1。performPolyUnsmooth.mel 默认一级，选项有保留原件和减少级数。AxisMeld 保持编辑模式 mesh.unsubdivide 不变。新增物体命令 mesh.object_unsmooth 和 .options 共用确认窗口，主项一级，选项可选一至四级，执行前显示操作范围与后果。

- 单一可见、静态、普通 SUBSURF 修改器只降低视窗 levels，最低为零，保留修改器与渲染级别。可撤销或从修改器面板调回。排除受管理的 smooth_display 预览、多修改器代理、动画和驱动、自适应细分、简化截断及跨场景对象。确认前复核同一修改器的运行时身份与参数。绝不绕过不支持的栈转用基础网格。
- 无修改器的单用户整张网格按 object_retopology 的可写性、变换、大小与目标签名限定，要求单连通、可见、方向一致的纯四边流形。bmo_unsubdivide_exec 使用 BM_mesh_decimate_unsubdivide_ex 的拓扑模式，原生两次迭代近似逆转一级细分。每级均要求面数恰好缩至四分之一、边界边数减半、欧拉特征不变，拒绝无效几何或局部减面。不能证明原先是否做过细分，不能还原平滑前的坐标。
- 全程处理私有 BMesh，最终只传位置及面环到同位独立线框物体，禁止渲染，原件保留且不改选择。不转移材质和属性，不创建动画或修改器。发布失败清理临时 ID。
- 单个活动选中目标或空选的明确悬停 UID。打开与确认采用同一视区、场景、视层和目标快照。参数或目标不再有效时取消，外层操作提供一次撤销。无外部依赖。

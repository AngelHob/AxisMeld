# 构建平面的视层显隐

本机 Maya 2026 defaultRunTimeCommands.mel 的 HidePlanes 经 buildDisplayMenu.mel:369、478 隐藏 sketchPlane，ShowPlanes 用 ls -planes 后 showHidden -a。AxisMeld 创建的是普通 Mesh，缺少同义类型位。仅在 polygon_extras._link 的 guide 分支、正式链接前为新 Object 写入专用布尔属性 _axismeld_construction_plane_v1。只接受原生布尔 True，不按名称、形状或显示属性补标旧物体。复制物体会保留身份，手动添加同名真值也等于声明此身份。该声明不意味着几何永远是平面。

Blender 的 Object.hide_set 只写当前视层 BASE_HIDDEN（rna_object_api.cc:151），与用户手工隐藏共用，撤销后不能靠临时缓存推断来源。因此采用更窄语义：

- display.hide_construction_planes 仅隐藏当前普通 3D 视窗中实际可见、明确标记的本地物体。遵循 Blender 原生隐藏撤销和隐藏后取消选择行为。
- display.show_construction_planes 始终由弹窗列出将解除视层隐藏的对象，明确包含此前手动隐藏者，确认才写。超过八项可翻页。无调用时快照的 EXEC 不执行。其他可见性限制不解除。按当前视层、同一窗口和视区重查目录、对象和网格身份、名称、恢复资格，任何变化要求重开。仅凭 UID 和上下文识别，名称仅作显示与过期判据。操作失败恢复本次修改和受影响选择。
- 仅支持物体模式可编辑场景，跳过链接与覆盖物体、其他模式、禁用视区、集合不可见和排除目标。局部视图、局部集合或关闭网格类型时不执行。作用于同一场景视层的所有窗格，不更改集合、全局可见性、渲染、网格或其他角色；既有显示全部与原生手动恢复路径不变。

待统一验收旧物及同名普通网格、平面副本、视层和集合隔离、取消、含手动隐藏者的明确确认、改名或换层拒绝、撤销和重做。无内核、键位、热盒生成或翻译变更。

# 分布实例刚体副本与独立求解场景

Maya 2026 的 MASHCreateUI.mel 将 AddShellDynamics、AddMashBulletSolver、AssignMashBulletSolver 交给 dynamicsUtils。MASHinitStrings.mel 的说明分别是对每个多边形壳应用刚体、新增求解器、将网络转到另一求解器。Blender 的 Scene 仅有一个 rigidbody_world，BKE_rigidbody_add_object 向此世界的集合添加并重置缓存。不得向现有世界追加副本或替换其求解器。Assign Solver 保持不可用。

## 两个独立操作

- mash.add_solver 只在当前本地场景从未配置或已无刚体世界、无遗留刚体或约束时，确认调用 rigidbody.world_add。只建空世界，后续由用户按 Blender 原生方式设置。它不接管当前分布或用作下面的模拟场景。
- mash.shell_dynamics 仅当前受管实例输出。复用 distribution_copy.BAKE 的 _state、_capture、_transforms 和现有预算，确认前后比对求值原型、实例顺序、矩阵、选择与来源。只接受一个连续封闭、绕向一致、有体积的多边形壳，不将多壳视作一个刚体。体积与邻接判定不提供自交检测。仅正向、无剪切的变换，按包围盒中心重置副本局部原点、把缩放烘到新几何上，不改原型。
- 通过 bpy.data.scenes.new 建立新场景，保留 Blender 默认时间、重力和模拟参数。只复制当前帧的顶点与面，独立物体和网格，不复制材质、属性、驱动或物理关系。原生 rigidbody.objects_add 新建该场景的世界和专用集合，逐个使用活动刚体和凸包。无地面，重叠物体可能弹开。由用户切到结果场景播放，不切源窗口、帧、模式或选择，不触发烘焙。
- context.cc 的 CTX_data_scene、CTX_data_view_layer 和 rigidbody_object.cc 读取上下文，明确覆盖 scene、view_layer、active_object、object、selected_objects 等，调用前核对身份和 poll，调用后逐个核对原生集合及组件。只回收本次新场景、其新专用集合和本次创建的物体与网格，失败不能完整回收时保留撤销。两项均由单个带 UNDO 的外层确认操作执行。

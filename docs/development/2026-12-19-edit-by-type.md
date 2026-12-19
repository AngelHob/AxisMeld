# 编辑菜单按类型清除所选物体上的数据

Maya 2026 的 defaultRunTimeCommands.mel 将 DeleteConstraints、DeleteMotionPaths、DeleteRigidBodies 分别交给 delete -constraints、delete -mp、deleteSelectRigidBodies。本次只在 Delete by Type 下接入两个限定范围的 Blender 操作。Delete All by Type 保持原状。

- `edit.clear_object_constraints` 清除所选物体的全部物体级约束，包括 Follow Path。骨骼约束、父子关系和关键帧不作清理。未烘焙的姿态可能变化，指向已删约束的动画路径可能失效。object_constraint.cc 的 object.constraints_clear 使用 selected_editable_objects，本身未标记 UNDO，因此由外层确认操作器负责撤销。
- `edit.clear_motion_paths` 只清物体运动路径显示缓存。object_edit.cc 的 object.paths_clear 默认遍历全部可编辑物体，必须显式传 only_selected=True。保留动画、Follow Path 约束和姿态骨骼路径，不宣称可删除 Maya 的路径动画节点。
- 刚体保留灰项。rigidbody_object.cc 中 rigidbody.objects_remove 遍历 selected_objects，进而调用 rigidbody.cc 的 BKE_rigidbody_remove_object。它可能清空未选约束物体的两个端点、变更集合并重置整个刚体世界缓存，无法只凭物体可写与选中保证局部操作。

入口使用当前来源视区的对象模式选择，要求活动物体也已选、全选区本地可写且与原生可编辑选择完全一致，播放中、界面锁定、关闭全局撤销时禁用。物体若属于多个场景，对同一个物体的修改在其它场景也可见。弹窗显示受影响物体数与范围，明确不会烘焙或清除动画。

打开时记录源窗口、工作区、场景、视层、视区、活动物体、完整选区与约束列表或缓存身份。只在确认时回到同一来源重查，若失效取消。快照仅在该次弹窗内持有，不保存名称或指针到配置。执行时再将原生上下文的可编辑选择收窄到实际受影响物体，不改选区、模式或动画设置。禁用无确认直接执行和再次使用旧确认。

后续集中验收关注未选与骨骼数据不变、含只读目标的混合选择、取消、选区或来源变化、单步撤销、用户关闭撤销，以及 Follow Path 在两个命令中的不同结果。

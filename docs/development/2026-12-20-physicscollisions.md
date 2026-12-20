# R815 碰撞体物理启用开关

Modify → Evaluate Nodes → nRigids 对应 Blender Collision 修改器的 settings.use。rna_object_force.cc 的 rna_CollisionSettings_dependency_update 在缺修改器时会创建。本入口限定已有 Collision 组件，复用 simulation_view 的已选网格、窗口、缓存、共享、驱动、撤销与分项确认，不增删修改器。MOD_ui_common.cc 中的显示开关始终开启，故不读写 show_viewport 来代替碰撞开关。

对话框明确标示物理碰撞状态影响所有视窗和最终渲染，恢复开关可能重新计算模拟。已有磁盘、外部、烘焙或不受支持的模拟时只列状态。检查场景被其他场景引用、参与对象、指针与原状态。写入前确认设置仍属于原修改器，不触碰刚体、时间、文件与缓存目录。

待验 MB-17 包括开启、停用、已有碰撞体但关闭、烘焙/共享只读、确认前切换来源、Undo。

仅开发，交互验收随首版统一安排。

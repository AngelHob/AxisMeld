# 主菜单 · 骨骼选择、IK 目标与名称

本机 Maya 2026 defaultRunTimeCommands.mel 的 SelectAllJoints 按 joint 类型选择，SelectAllIKHandles 选 ikHandle 和 hikEffector，ToggleJointLabels 调用 displayJointLabels 2 在选中层级切换 drawLabel。三处沿用原菜单位置，名称说明 Blender 实际作用范围，不使用绑定菜单或切模式。

* 选择可见骨骼仅限姿态模式或单骨架编辑模式。沿用 adapter._selection_operation 已用的 pose.select_all 和 armature.select_all，固定 SELECT，限制原生上下文中的可见且未锁定骨骼。姿态按当前可选骨架过滤。编辑态沿用 Blender 对相连父骨尾端的共同端点处理，见 armature_select.cc。物体模式不回退到选择全部物体，不新增快捷键。
* IK 物体目标沿用 Hook Targets 的当前视层来源、当前视区可选目标规则。仅查看骨骼的有效、未静音且有影响的 IK 主目标，排除子目标、同物体、极向目标、Spline IK 与无目标约束。只处理可选物体集合内的差异，空匹配或失败保留原选择及活动项。仅在执行时遍历骨架。
* 骨骼名称使用活动 Armature 数据的 show_names。它影响所有显示该骨架的视区并随工程保存，不提供 Maya 关节语义标签、分支过滤或尺寸。仅允许本地、单用户、可编辑且没有受动画控制的数据。开启须有骨骼和文本叠加，不强制修改这些视区开关。关闭保留恢复路径。已有 Show → Joints 控制骨骼叠加，功能不同。

骨架编辑的 editarmature_undo.cc 只保存编辑骨骼与集合等信息，不保存 ARM_DRAWNAMES。因此仅在物体或姿态模式且有全局撤销时允许修改名称显示。M3 骨架编辑入口只放行骨骼选择，姿态另放行名称。操作一次撤销，菜单状态只读。待集中验收多骨架、隐藏和选择锁、局部视图、空目标、共享数据拒绝及名称跨视图更新。

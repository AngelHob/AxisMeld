# 显示与隐藏的控制物体角色

display_targets.target_objects(layer, family) 只读视层内所有者的直接 RNA 引用，按物体身份去重。与现有 IK 和球形 Cast 选择一致，由调用方再取当前视层中实际可操作的目标，处理类型过滤、局部视图、显示恢复、选择和撤销。这里不读取名称、不递归父级、不切换模式。

- IK_TARGET 沿用 select_bones.ik_target_objects。KINEMATICS 增加视层内全部骨架物体。
- SPHERE_CAST 逐字沿用 modeling_common_ops 的球形 Cast 条件，不把圆柱、立方或无引用的修改器算入。
- SKIN_RIG 取普通 Armature 修改器直接引用的整副骨架，不把父子关系、约束和骨骼名称当作绑定。按修改器关联识别，不检查当前帧是否存在非零权重，也不依赖修改器当前视窗显示。
- BONE_CONTROL 只取有效、未静音、影响大于零的姿态骨骼约束。六类直接变换约束检查 target/subtarget，IK 单独检查 pole_target/pole_subtarget；主目标即使指向骨骼也不排除独立的极向 Empty。普通 IK 主目标走现有 IK 分类。其它 Empty、物体自身约束和自定义骨骼形状不纳入。

未知角色返回空集。模块不写绑定、选择或显示状态。

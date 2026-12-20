# 刚体世界与所选刚体约束求值开关

本机 Maya 2026 defaultRunTimeCommands.mel 的 EnableRigidBodies 和 EnableDynamicConstraints 分别调用 doEnableNodeItems true rigidbody 与 dynamicConstraint。Blender 对应的两个真实开关范围不同。沿用 simulation_view 的打开清单、明确确认、来源复核和撤销，主菜单用省略号，避免用一个勾表达整批约束。

- 场景刚体世界只写 Scene.rigidbody_world.enabled，无需选中物体，涉及整个场景所有视图层和渲染，包含隐藏物体。不写单体刚体 enabled，不创建世界或成员。rna_rigidbody.cc 的世界开关对应 RBW_FLAG_MUTED，无法从它推断当前时间是否在运行模拟。
- 所选刚体约束仅对属于该世界、两端为不同有效刚体的明确选中约束逐项写 enabled，不写物体约束 mute。该 RNA 会更新 Bullet 约束并令当前点缓存过期。世界关闭时允许预设约束，提醒要启用世界才有影响。两种操作均写入工程，可能改变关联物体运动和渲染结果。
- 只支持本地独立世界集合、单个未烘焙内存缓存和起始帧或更早。跳过播放、拖时间、自动键、渲染、烘焙、磁盘或外部缓存、跨场景和共享实例、动画驱动开关及其他模拟依赖。确认前复查成员及约束端点、缓存、活动设置、场景和来源。限制与 rigid_cleanup、simulation_view 共享。不开关其他模拟，不清理缓存，不切帧。原生撤销仅保证恢复开关，不能保证恢复之前的临时模拟。

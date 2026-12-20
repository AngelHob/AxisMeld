# 所选物体约束和骨架 IK 求值开关

Maya 2026 defaultRunTimeCommands.mel 把 EnableConstraints 和 EnableIKSolvers 分别交给 doEnableNodeItems 的 constraint、iksolver。Blender 中 rna_constraint.cc 的 mute 与 enabled 共享 CONSTRAINT_OFF，写入时会调用 rna_Constraint_update。constraint.cc 以该位判定影响，armature_update.cc 的 Spline IK 也检查 BKE_constraint_has_influence，iksolver_plugin.cc 和 itasc_plugin.cc 使用相同标志。沿用原生 mute，不替换求解器，不承诺停止所有计算。

两个入口在物体模式下分别列出所选物体自身普通约束与所选骨架的全部姿态骨 IK / Spline IK（含隐藏骨）。不改普通骨约束、选择、目标绑定、影响值和全局设置。静音会影响所有视区、动画姿态和渲染，并随工程保存。操作限定当前可见可选本地对象，排除隔离、播放、自动插帧、链接覆盖、非独立场景、集合实例、驱动及 NLA。允许物体和骨骼变换关键帧，约束开关有动画时拒绝。

参照 node_evaluation.py 的会话记录。按场景、对象、类别存纯值身份及本次从开到关的约束，手动静音项不在恢复名单。弹窗展示可执行动作、数量和分页名单，同时存在两种操作时可明确切换，默认优先恢复。源窗口、页签环境、选择、帧、约束身份、顺序、目标、静音状态和记录在确认时重新比对。外部重新启用、换栈或换对象时旧记录失效，文件切换清空，撤销和重做按仍可识别的原对象和静音状态复核。失效后保留手动的原生控制。只写实际名单，一次撤销，写入失败反向恢复，无法完整恢复时保留撤销机会。

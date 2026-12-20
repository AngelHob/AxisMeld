# 简单表达式驱动求值

Modify > Evaluate Nodes > Expressions 映射为所选物体自身的简单 SCRIPTED 驱动。rna_fcurve.cc 的 FCurve.mute 对应 FCURVE_MUTED，anim_sys.cc 在驱动求值时跳过该位。Driver.is_simple_expression 使用 fcurve_driver.cc 的 BKE_driver_has_simple_expression，仅检查原生简化表达式解析器是否接受。只读表达式和声明，绝不使用 Python 求值、手动触发依赖图评估或更改 Auto Run。影响所有视窗与渲染，静音开关会随工程保存。

复用 driver_cleanup 的直接变换、公开标量、锁定、共享、外部引用身份与修改器条件。跳过有活动复杂脚本的物体，保护失效、动画、隐藏、链接与受限制的驱动。不写原先的静音项或其它数据块。变量仅支持当前场景本地物体的变换和直接数值输入。原生求值由 Blender 自身管理，不保证改变求值后的外观不变。

参照 constraint_mute 按会话登记实际暂停项，存场景、物体、曲线、驱动和变量等纯值，不按路径寻找替身。外部重新启用、换驱动、撤销重做导致身份变化或重开文件时旧权限失效。弹窗逐项展示来源、表达式、可执行的暂停或恢复及保护原因，混合状态明确选择一类，确认时复核来源与完整名单。只写 FCurve.mute，失败反向恢复，异常时保留原生单步撤销。

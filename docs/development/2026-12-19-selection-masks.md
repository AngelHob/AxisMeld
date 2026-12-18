# 按类型选取钩挂控制物体

本机 Maya 2026 的 defaultRunTimeCommands.mel 与 setSelectMode.mel 区分曲线/曲面参数点、编辑点、Hull 和等参线。Blender 传统曲线编辑器和曲面编辑器的控制点已有 selection.control_points 入口，网格边已有独立命令。按物体拾取预设也不增加组件域。相关灰项保留。SelectAllWires 选择 wire 变形器节点，无法用线框显示或曲线物体替代。

SelectAllClusters 则通过 listTransforms -type clusterHandle 选择控制物体。项目 modeling_shapes.py 的 CreateCluster 创建原生 Hook 和 Empty。Blender object_select.cc 的 select_grouped_object_hooks 只处理一个活动物体。这里按同一 Hook 引用关系合并当前视层所有宿主的目标，保留暂时禁用的 Hook 与隐藏宿主仍在使用的控制器。MOD_hook.cc 对非空 subtarget 可能使用姿态骨，故不冒选其整副骨架。用 Hook Targets／钩挂控制物体明示实现范围，既不按名字也不按 Empty 类型判断。

在物体模式执行 Select → All by Type 的原参考行。只在执行时扫描，按对象引用去重。screen_ctx_selectable_objects 通过 BASE_SELECTABLE 使用视区可见性、局部显示、对象类型拾取过滤及集合或物体限制。在这个可选范围内替换选择，其他项保持原状。保留仍属于目标的活动物体，否则依视层顺序指定一个。无可选目标时取消并保持现场。沿用 m3_select 的单次原生撤销，无新快捷键、配置或几何变更。

待验含同一控制器跨多个物体、不同控制器同一宿主、非 Empty 控制器、骨骼、禁选和无匹配、两视区拾取过滤以及撤销。灰表及生成清单由主线程整合，此阶段不验证。

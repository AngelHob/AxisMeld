# 复制另一场景的 Bullet 求解参数到新分布刚体场景

## 依据和范围

Maya 2026 安装目录 plug-ins/MASH/scripts/MASHinitStrings.mel 的 kAssignSolverLongAnnot 和 MASH/dynamicsUtils.py 的 DynamicsAssignSolver.assignNewSolver 以分布网络及指定的求解器为输入，已有动力学时断开旧连接，尚无动力学时先建动力学节点。Blender 的场景有唯一刚体世界，已有分布壳副本也没有可靠的来源标识。沿用 [分布动力学](2026-12-20-mashdynamics.md) 对原生世界和缓存的保护，只支持给受管 Instances 分布的全新模拟选参数来源，不替换现有关系，不按名称猜测旧模拟。

mash.assign_solver 在同一确认框中选择另一本地非覆盖场景的刚体世界，列出源分布、结果场景基础名、四项来源参数。只读取当时 RNA 上的 time_scale、substeps_per_frame、solver_iterations 和 use_split_impulse，和 Blender 原生 rna_rigidbody.cc 的范围一致。读取原值，不切场景、不求值其它帧、不带动画。场景重力、帧率、时间范围、启停、缓存及刚体集合完全独立，采用新建时的默认值。不同于 mash.add_solver 空世界或 mash.shell_dynamics 默认设置，必须显式选参数来源并勾选确认。

## 提交及恢复

复用 distribution_dynamics 的 _state、_capture 和 _create，保留单壳和几何预算。候选场景在调用时按 ID、名字、世界地址和四个值冻结为纯值，改选取消勾选。确认时回到来源视区重取分布与供体，拒绝重命名、配置或身份变化。只对刚在全新场景建立的世界写入并读回这四项。RNA 的更新会重置目标世界缓存，因此绝不使用链接场景副本或设置已有世界。新场景用自定义属性保存分布场景名、对象名、来源帧、参数场景名和当时四项，作为历史记录，不作为可跟踪的关联。发生异常进入原生副本创建的既有回收路径，不完整回收保留单步撤销。无需新增操作器或注册类。

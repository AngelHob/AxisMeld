# 选择菜单中的物理物体分类

Maya 2026 的 defaultRunTimeCommands.mel 用 listTransforms 选择 fluidShape、particle、nCloth 和 rigidBody 的物体，用 ls -type rigidConstraint 选择刚体约束。Blender 的这些角色可以同时存在于同一物体，单靠 object.select_by_type 无法区分。保留现有几何类型、Hook 和曲线控制器入口。新入口只选择承载相应数据的物体，无需起始选区。

| RTC | 命令 | 判断范围 |
| --- | --- | --- |
| SelectAllRigidBodies | selection.rigid_bodies | 有 rigid_body 的主动或被动物体 |
| SelectAllRigidConstraints | selection.rigid_constraints | 有 rigid_body_constraint 的约束物体，排除仅被引用的物体 |
| SelectAllFluids | selection.fluid_domains | FLUID 修改器的 DOMAIN 且有域配置，排除仅作流入、流出或碰撞的物体 |
| SelectAllParticles | selection.particle_emitters | 粒子系统设置为 EMITTER 的物体，不选择单个粒子、毛发或实例物体 |
| SelectAllNCloths | selection.cloth_objects | 有 CLOTH 修改器的物体，排除单纯碰撞体 |

类型取自物体原始配置，修改器关闭视口求值仍属于该类。无需缓存、播放或启用模拟，不追踪依赖或创建绑定。菜单轮询只看当前三维视区及物体模式，执行时才读取当前可选物体。

沿用 m3_select 中控制器选择的范围。screen_context.cc 的 selectable_objects 使用 DNA_scene_types.h 的 BASE_SELECTABLE，已合并局部视图、视层、物体类型拾取掩码和选择限制。仅替换该范围内的选择，保持范围外原有选择。没有匹配或当前已经满足时取消，不清空选择。优先保留仍匹配的活动物体，否则使用可选顺序中首个匹配者。使用原生 UNDO，写入异常按原选择与活动物体恢复。

后续集中验收覆盖混合角色、空结果、局部视图、锁定、已有匹配活动物体、撤销及模拟配置保持不变。

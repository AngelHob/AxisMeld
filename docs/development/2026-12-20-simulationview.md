# 模拟修改器视窗求值清单

Maya Evaluate Nodes 的 Fluids、nCloths、Particles 在这里仅对应 Blender 所选本地网格的 FLUID、CLOTH、传统 PARTICLE_SYSTEM 修改器。MOD_ui_common.cc 对这些修改器提供 show_viewport 与 show_render；其第 412 行明确 Collision 和 Surface 始终开启，collision.cc 的碰撞关系还依赖 deflect，所以 nRigids 保留禁用。

rna_modifier.cc 的 show_viewport 更新会标记 ID_RECALC_GEOMETRY。deg_builder_relations.cc 在模拟输入变化时传播失效，pointcache.cc 的 BKE_ptcache_id_reset 可清除后续帧，fluid.cc Replay 可在求值时写盘。避免把此功能描述为无缓存副作用的临时开关。保守检查当前场景的模拟与实例风险，磁盘、外部、正在或已经烘焙、回放、暂停的流体缓存和无法查明的缓存仅展示状态。流体域限非烘焙 Modular/All，布料与普通粒子限起始帧之前或起始帧的非磁盘内存缓存，编辑过的粒子系统及毛发动力学受保护。内存模拟可能重新计算，明确告知。没有 bake、free、清盘、改时间、强制求值、修改物理设置或渲染开关。

沿用 node_evaluation 的单次撤销和原窗口来源，菜单轮询仅查所选对象，弹窗和执行时复核完整清单、场景缓存状态、修改器身份、时间与实际开关。每行显示物体、修改器、类型与原状态，勾选框初始化为本来的值，原来关闭的条目只有用户明确勾选才开启。限 32 项，分页。变更后需再次确认，整组写失败回退。保护的行供只读查看，缓存风险时指出阻挡对象和原因。开关影响所有视窗，随文件保存。

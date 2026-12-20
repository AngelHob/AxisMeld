# 已选网格的模拟组件移除

Edit → Delete All by Type 的四项采用明确标注的已选范围。每个目标必须为本地独立、可见可选、未共享的物体模式网格，所有已选项都必须只有一个对应的普通修改器，最多 32 项。按名称逐项预览，显示实际组件和影响，用户主动勾选确认。发现未列入的隐藏选择、库、覆盖、跨场景、实例、动画、外部引用、未知依赖或其它模拟时拒绝整批。未选普通物体保留。

## 原生范围

- nCloths → 选中网格的 Cloth。只允许一份未烘焙、未在烘焙的内存缓存，时间不得晚于模拟起点。拒绝外部碰撞集合、形态键和力场集合。
- nRigids → 选中网格的 Collision。用 object_modifier_remove 的碰撞分支关闭 deflect，不删除物体或刚体。其它物体有依赖模拟时不操作。
- Particles → 独立的传统 EMITTER。只允许普通牛顿或无物理、无实例与目标的单系统，排除毛发、FLIP、已编辑系统、共享设置、外部或烘焙缓存。particle.cc 中 object_remove_particle_system 同时会处理流体、动态绘画关联和设置用户计数，因此排除混合栈，列明设置名及孤立风险。nParticles 不重复映射。
- Fluids → 仅限场景中没有域时的网格流源、效应器。排除粒子源、纹理输入、域和回放，不读写缓存目录。Dynamic Constraints 的刚体约束子集已有 R748 入口，不重复。

## 执行边界

复用 simulation_view 的时间与缓存判定、layer_cleanup 的来源和共享条件及原生 Object.modifiers.remove。RNA rna_Object_modifier_remove 调用 ed::object::modifier_remove，原生依赖图随之刷新。先核对当前来源、用户选择、修改器与设置、缓存和外部引用，再在单个 UNDO 操作内移除。移除影响所有视图层、视口与渲染，内存模拟可能需要重算。操作不切模式或帧，不删除物体、网格、集合、文件和粒子设置 ID。原生组件释放后不能靠 RNA 无损重建，部分失败时保留该步撤销并提示。

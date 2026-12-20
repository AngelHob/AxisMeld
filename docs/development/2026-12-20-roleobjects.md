# R682 按对象角色选择与显隐

Select > All by Type 下已有 Particles（selection.particle_emitters）和 Rigid Constraints（selection.rigid_constraints）。现有选择器分别要求至少一个 settings.type 为 EMITTER 的真实粒子系统和非空 rigid_body_constraint。保留原条目、选区处理与无匹配取消。nParticles 与 Dynamic Constraints 的同义检索交目录整合，不在同一菜单重复创建按钮。

Display > Hide / Show 以 HideNParticles、ShowNParticles、HideDynamicConstraints、ShowDynamicConstraints 映射到现有 visibility_family。只针对发射器物体或约束物体本身。复用选择器的 _matches，排除纯毛发、只有刚体的物体，不依赖名称或限定必须为某类空物体。只在执行或确认时检查实际类型开关及相机过滤，无每帧关系扫描。

沿用物体模式、当前视图层、非独显、可编辑本地对象限制。隐藏只作用于可见者。显示先排除全局隐藏、不可见集合路径等，再列出本视图层手动隐藏的匹配对象，确认时重新计算名单。原生层级应用后若其他过滤仍阻止显示，沿用原有整批恢复。不清除集合、全局可见性或视区过滤，不设置粒子标记，不改模拟及渲染设置。

# R388 动力学关系入口 · 活动物体的力场权重

Windows 和 Panels 共用 window.field_weights。沿用 window_motion_paths 的源窗口检查和 window_render_properties 的独立原生面板。限 Maya 三维视图物体模式的可见、已选、本地可编辑活动物体，多选仍只操作活动物体。只展示已有布料、软体、流体域和非流体传统粒子设置的效应器集合和场权重。刚体世界影响全场景，动态绘画依赖画布表面和滴落状态，继续留在原生属性。未实现 Maya 的逐物体动力学连接图。

按 Blender properties_physics_cloth、properties_physics_softbody、properties_physics_fluid 和 properties_particle 的权重面板读取原数据。单项直达，多个系统用原生弹出菜单按类型、修改器或粒子系统名和粒子设置名分开。只传递纯值来源与编号，不设置活动索引。来源含原窗口、工作区、视区、场景、视层、物体和系统清单，松手、选项提交及面板重绘时重新解析。编辑控件由 properties_physics_common.effector_weights_ui 绘制，直接提交原属性，关闭保留修改。

只读保护包括共享场景中的物体、共享或链接粒子设置、已编辑粒子、烘焙中、已烘焙和外部点缓存。多场景与缓存状态仅在打开具体面板时读取，不在悬停菜单中遍历。遵循原生面板的引擎支持，保留 RNA 自身的只读规则。仅显示现有集合指针与权重，不创建数据、不调用烘焙或清缓存。按 rna_object_force.cc，实际编辑会触发原生依赖更新和模拟重算，未烘焙的预览可能失效。

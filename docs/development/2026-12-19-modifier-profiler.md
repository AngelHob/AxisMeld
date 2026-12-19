# 当前活动物体的修改器耗时

Windows → General Editors → Profiler 使用 window.modifier_profiler。Blender 的视口性能 HUD 提供整体耗时，节点叠加提供节点耗时。这里仅列出活动物体在当前视层的修改器最近记录，不提供 Maya Profiler 的时间线采样、帧统计或导出。无需切换编辑器。

* modifier.cc 的 ScopedModifierTimer 在作用域结束时写入耗时秒数。rna_modifier.cc 的 execution_time 仅在已求值物体上有意义。以毫秒降序排列，不累计并行耗时。关闭视口显示、零值、非有限值或没有求值副本都不记成零耗时。计时可能来自先前求值，不宣称与当前帧对应。
* 从 view_layer.depsgraph 获取当前已有视口图。rna_layer.cc 只调用 BKE_scene_get_depsgraph 查找，缺失则提示。ID.evaluated_get 必须返回源物体对应的已求值副本，以修改器 persistent_uid、类型与名称核对堆栈，过时则提示。只读当前物体，不遍历场景。
* 通过 WindowManager.popover 显示纯值快照。避免 bpy.ops 包装器打开时主动更新挂起数据，不调用 evaluated_depsgraph_get、图更新或时间操作。翻页与刷新由弹层原生按钮触发，在同一窗口、工作区、视层和视区复核来源。翻页针对同一物体和快照，刷新明确重新读取当前活动物体。没有定时器、全局缓存、工程或设置写入。
* 待集中核对多页、未求值、视口停用、刷新换选及跨视区失效。

# 缓存 → 几何缓存 → 所选网格的视口缓存修改器

Maya 2026 AniGeoCacheMenu.mel 和 defaultRunTimeCommands.mel 中 DisableAllGeometryCache、EnableAllGeometryCache 以 setCacheEnable 0/1 0 {} 处理选择。仅绑定 menubar.cache.geometry_cache 下这两条原行及其 RTC。Generate 的 XGen 和 FX 的 nCache 使用不同系统，不联动。

Blender rna_modifier.cc 将 show_viewport 映射到修改器实时求值位。仅操作所选可见网格上已有的 Mesh Cache、Mesh Sequence Cache。开启会包括此前手动关闭的项，可能从磁盘读取已有缓存，不保证文件存在或效果成功。对同一物体所有视窗及其实例有效，可能改变依赖它的下游预览。原模型修改器状态随工程保存，保留 show_render、文件、播放与其他修改器。不开烘焙、不改缓存路径和选择、不创建或删除数据。

入口只读选中项，确认前按原窗口及视区重新求目标和核对物体、网格、修改器、缓存来源及显示状态。确认列出实际改动清单，未选中或未列出的项不写。要求目标可选、本地、单场景、可撤销，拒绝驱动或关键帧控制的视口开关及复杂 NLA 目标。按 context_history._bulk_apply 只翻转与意图相反的项，沿用失败回退，独立操作器提供一次撤销。

GPU Cache 的 GpuCacheRefreshAll 在 gpuCacheCreateUI.mel 调用 gpuCache -refreshAll。Blender io_cache.cc 的 cachefile.reload 读取属性上下文的 edit_cachefile，BKE_cachefile_reload 释放共享求值句柄，并不等于刷新 Maya GPU 缓存，可能波及未选对象，保留灰项。

待验混合启停、共享缓存文件与同网格异物体、确认时目标或路径变化、取消与撤销、已动画开关、渲染开关不变。

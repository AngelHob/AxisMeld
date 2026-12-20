# R734 · 当前软体的缓存面板、范围和状态

Maya defaultRunTimeCommands.mel:21998–22019 将 CreateDiskCache、CreateDiskCacheOptions 传给 performDiskCache，GlobalDiskCacheControl 指向全局缓存属性。others/performDiskCache.mel 包含时间范围和采样参数。这里限定为当前选中网格已有的 Blender 软体目标，沿用 R730。没有新建 Maya 缓存文件或全场景操作。

- 正文“打开软体缓存面板…”只导航。与 properties_physics_softbody.py 的 PHYSICS_PT_softbody_cache.draw 一样，调用 properties_physics_common.point_cache_ui，将复核后的修改器 point_cache 显式绑定给原生控件。无需修改原有属性编辑器或图钉。原生面板的磁盘、烘焙和清理按钮由用户本人另行操作。面板顶部警告磁盘切换和烘焙可能写入或清空缓存，底部带“全部”的操作作用于整个场景。
- 参数格“软体内存缓存范围…”只为单个未烘焙、非外部、非磁盘缓存设置模拟起止，可选当前播放范围或自定义。确认前不写，保持时间、播放范围、步长及其他属性。RNA 的 frame_start/end 为独立范围字段，步长的更新回调会直接置过期，故不写步长。后续模拟可能需要从新起始帧顺播重算。
- 属性“查看软体缓存状态…”仅显示活动缓存名和总数、介质、范围、步长、烘焙、过期和跳帧等信息。多缓存可查看当前项。避免使用会逐帧查询磁盘的 cache.info 识别空缓存。
- 复用 R730 物体和运动检查，基于原视区来源、单场景网格、软体修改器及活动缓存身份复核。仅直接调整范围的操作器有 UNDO，热盒释放后再弹出原生面板。没有缓存时不创建。

不自动接磁盘写入。rna_object_force.cc 的 rna_Cache_toggle_disk_cache 进入 pointcache.cc 的 BKE_ptcache_toggle_disk_cache 和 BKE_ptcache_mem_to_disk，会清除目标旧内容再迁移；BKE_ptcache_bake 的单对象分支也能调用 PTCACHE_CLEAR_ALL。[BlenderProc 的公开物理流程](https://github.com/DLR-RM/BlenderProc/blob/main/blenderproc/python/object/PhysicsSimulation.py) 面向刚体并主动释放烘焙，不符合保留用户缓存的限制。此处不引入库，不自动执行 ptcache 操作或更改保存状态。

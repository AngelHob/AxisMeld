# PC2 缓存剪辑副本

Maya 2026 的 startup/AniGeoCacheMenu.mel、defaultRunTimeCommands.mel 将追加、替换帧和删除帧分别转入 performAppendGeometryCache、performReplaceGeometryCacheFrames、performDeleteGeometryCacheFrames。追加支持指定时间范围与采样，替换和删除有当前帧、起止范围。doCreateGeometryCache 的 merge 分支另用 doMergeCache 处理空档等情形，不能借拼接替代。

Blender MOD_meshcache_pc2.cc 只读样本，MOD_meshcache.cc 的 SCENE/FRAME 映射按帧乘比例再减偏移。[Blender 官方归档插件](https://github.com/blender/blender-addons/blob/main/io_export_pc2.py) 是 GPL-2.0-or-later 的导出器，未找到可直接复用的剪辑操作。复用本项目 mesh_cache_create 的本地路径保护、文件头、拓扑摘要和弹窗交接，不新增格式或外部依赖。

仅从当前选中网格各自绑定的一个本地 PC2 读取，按文件头帧号工作，要求修改器时间映射与文件头一致。活动为 A，拼接及替换另选 B。两者须同索引拓扑、轴向与翻转、步长一致。PC2 不含顶点身份和坐标系，须用户确认原文件点序和局部空间相符。正文追加整个 B 到 A 末尾，替换取当前帧同时间的 B 样本，修剪移除 A 当前帧并前移其后样本。选项按文件样本序号选择连续范围，显示实际帧时间，禁止空输出和插值。仅保留 A 的起帧与步长，不求值、不处理时间间隙、混合和模拟，Merge 保留禁用。

选路径前仅记录当前工作区、场景、网格、绑定、时间和拓扑。用户选新路径后才读取文件头，显示输入、输出、大小、时序、未保存警告。确认后再核来源，定时分块复制所需坐标并检查有限性，取消或文件变化时不发布。完成前复核文件身份、时间戳、范围和当前上下文，只以不覆盖方式发布同目录临时文件，不重定向修改器。新文件不随场景撤销，后续可用原替换绑定入口。

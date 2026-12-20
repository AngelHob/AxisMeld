# 外部归档刷新与网格缓存解除分配

## 对应范围

- maya.menubar.cache.gpu_cache.refresh_all / GpuCacheRefreshAll 对应“请求刷新本层外部归档…”。仅为已启用的网格序列缓存修改器、物体变换缓存约束读取其 CacheFile。只处理当前视图层可见可选、本地、用途完整可列出的归档。按数据块去重。跳过未支持的格式、分层归档、链接、跨场景、未列出用户和受驱动的来源。与 Maya GPU 加速或刷新所有应用无关。
- maya.menubar.cache.geometry_cache.delete_cache / deleteGeometryCache 对应“解除所选网格的缓存分配…”。同位置 .options / geometryDeleteCacheOpt 可仅处理活动物体和指定修改器类型。保留 cache_view.py 仅切换视口开关的入口。解除分配同时影响视口与渲染，保留修改器、原始网格、磁盘文件及其它用户的分配，不烘焙、不改变约束。不跨接 Generate 或 nCache。

## Blender 实现依据

io_cache.cc 的 cachefile.reload 从 CTX_data_edit_cachefile 取 edit_cachefile，用临时上下文定向，逐个触发 BKE_cachefile_reload。cachefile.cc 释放求值句柄并标记后续读取，无法确认磁盘读取成功，也不能通过撤销恢复旧的外部内容。按 Blender 构建支持限定 .abc、.usd/.usda/.usdc/.usdz。原生归档加载可能访问关联文件，确认前不检查文件存在性、不主动求值、不触发重载。对未保存或有改动的工程额外确认风险。

rna_modifier.cc 和 MOD_meshcache.cc 中 MDD/PC2 以 filepath 绑定，置空即停止求值，用户可撤销恢复路径或重新指定文件。MOD_meshsequencecache.cc 以 cache_file 绑定，清空指针停止求值而保留 object_path。通过 Blender 原生 RNA 引用计数识别最后一个真实用户，先启用该本地 CacheFile 的伪用户，允许从修改器重新分配。对未解除的其它用户不修改共享归档。

## 事务

菜单只做来源与能力检查，打开时列出对象、修改器或约束、路径及跳过理由。场景、视区、选择、帧、用户、修改器身份、绑定和设置在确认时重读。选项变化需重新确认。解除失败按保存的本次绑定反向恢复，只有完整恢复后才撤回新加的伪用户。恢复中断保留外层撤销。刷新仅发请求，逐项报告成功请求数与未完成数，独立于解除操作的工程撤销。

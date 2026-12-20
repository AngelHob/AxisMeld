# 受管分布点轨迹副本

Maya 2026 plug-ins/MASH/scripts/MASHaddTrailsToParticles.mel 将粒子位置接入 MASH_Trails.positionInPP。AddTrailsToParticles 同行在本机提供 mash.distribution_trails。仅为一个 AxisMeld 实例或散点分布输出静态世界空间轨迹，保留原物体和原选择。与物体原点运动路径区分，曲线记录的是每一个分布点。无粒子模拟、线宽、衰减和实时更新。

复用 R777 distribution_cache._capture、_state、_sample，逐次核对分布来源、行列、原型与按行排列的局部点序。只用场景独有、本地单用户网格及节点树。拒绝实化、其它节点网络、模拟、缓存、切镜、帧回调、重映射和忙碌状态。允许根矩阵和间距随时间变化。以当前帧和子帧为末端，向前按整数步长取样，回溯量不整除时首段较短。上限 128 次与 131072 个样点。确认后独占 mesh_cache_create 的采样锁，定时器逐帧读取，Esc、失焦或来源变化终止。沿用原时间归属规则，仅在时间未被外部接管时复帧。恢复后重新比对调用快照再创建一个不渲染的 3D POLY 曲线物体，静止点不输出，失败回收，成功一次撤销。

MASHconnectToType.mel 需要 Type 排版壳与分布点逐字符持续对应。Blender node_geo_string_to_curves.cc 从字符串重新排版，无法直接保留既有 FONT 对象逐字格式及 SVG 壳身份。GitHub 检索未找到可直接整合的双向身份方案。Connect MASH to Type/SVG 保留禁用。

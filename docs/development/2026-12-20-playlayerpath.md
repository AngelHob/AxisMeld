# R548 显示层播放开关与多路径可见性

调用端仅在交互播放时传入已同步的原始 ViewLayer、当前 View3D 和关闭 P 的集合 session_uid 集合。无规则直接返回空集。辅助函数只返回临时排除的原物体 session_uid，不写集合、Base、实例源或渲染状态。

沿用 blenkernel/intern/layer.cc 的 layer_collection_sync、layer_collection_local_sync 和 BKE_base_is_visible。沿各个 LayerCollection 路径继承禁用视区及父级 P 关闭状态。普通视区沿用层眼睛，局部集合模式用本视区位取代眼睛，排除的分支不提供可见路径。场景根直接成员也参加合并。

先按路径把集合分别归入可播放和关闭两组，不按集合身份提前剪掉子树。只取仅有关闭路径的集合直接成员，再扣除任一可播放集合的直接成员，最后与当前视区实际可见的 Base 相交。只遍历本视图层、相关直接成员和本层 Base，不递归跟入实例集合，不建立或刷新原生缓存。

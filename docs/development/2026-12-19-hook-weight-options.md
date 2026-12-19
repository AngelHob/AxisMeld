# Deform 的 Cluster 与镜像权重选项

Maya 2026 的 CreateClusterOptions 调用 cluster.cmd_create 1。MirrorDeformerWeightsOptions 使用 performMirrorDeformerWeights，含镜像平面与方向。两个方格分别保留 CreateCluster 与 MirrorDeformerWeights 的原正文，使用 Blender 可表达的参数。

* Cluster 沿用 m3_hook 的 object.hook_add_newob，允许在确认前设世界 Z 位移，零值在原位绑定。位移会直接带动选点。限单个本地编辑对象、可见网格选点或传统曲线与曲面控制点。贝塞尔仅接受左右柄和锚点选择一致的完整点。object_hook.cc 会重建编辑数据，不能跨调用保存 BMesh 元素引用，也不允许空选回退为活动顶点组。按新 Hook、实际绑定索引、新 Empty 和目标集合认领结果。回滚只处理可证明属于此次绑定的配对，不遍删场景新增 ID。
* 镜像仅使用 object.vertex_group_mirror 的本地 X 位置或唯一对称拓扑配对，关闭全部组和组名翻转。object_vgroup.cc 未检查锁，单侧被选时还会从无权重的一侧写零。仅允许未锁的有权重活动组，限单选物体无绘制遮罩或编辑网格全点选定。只交换成对权重和成员身份，不支持指定单向复制。未配对的点沿用原生跳过规则。拒绝隐藏点和原生编辑镜像临时层同名冲突。
* 两条路径均拒绝共享、链接、局部视图和动画播放。打开与确认时比较来源、对象、选择、数据和有关参数，确认前不写入。复用原生同步执行，外层一次撤销，不记为可重复命令。限制 25 万点，镜像另限 100 万边。原生成员权重的所有消费者会看到变化。

后续集中验收关注非零与零偏移、切换选区取消、活动组锁和其他组不变、拓扑无配对及一次撤销。

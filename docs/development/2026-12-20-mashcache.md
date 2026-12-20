# 分布点或实化网格缓存（PC2）

Maya 2026 的 MASHCreateUI.mel 与 MASHruntimeCommands.mel 将 CacheMashNetwork 交给 MASHcacheRedirection。保留 maya.menubar.mash.utilities.cache_mash_network，命令 mash.cache_network。AxisMeld 原生 instance_distribution._build 的输出只有实例、实化网格或散点网格。Blender object_bake_simulation.cc 的单节点烘焙要求已有 Bake 或 Simulation 节点及对应 ID。不给用户节点树插入节点，也不写 Maya 网络文件。

- 与 distribution_copy 共享受管网络、物体、视区和输入身份判断。仅允许单选本地分布根和原生受限节点类型。默认实例输出读取求值后 instance_transform 的平移，逐项与原网格排列顺序核对，只写点。仅点输出读取真实散点网格并对照同一顺序。两者可用于相同排列的“分布点转网格顶点”副本。实化输出只读完整求值网格，原型只允许保序变形，要求尺寸和索引拓扑逐帧保持。超预算退回实例时拒绝实化缓存。
- 只写根局部 XYZ。PC2 无拓扑、旋转、缩放、材质和对象世界运动，手动绑定必须保持对应点序及坐标空间。仅比较索引拓扑无法推断任意重排后的物理身份，排除排序、额外几何节点、模拟等。固定行列与输出模式，允许间距随帧变化。
- 复用 mesh_cache_create 的原生文件选择、显式确认、帧区间、体积预算、单一采样会话与模态生命周期。当前场景有帧回调、切镜、刚体、缓存或额外节点修改器时拒绝。只在打开和确认等边界扫描场景，采样中逐帧重查目标。Esc 或失焦停止，按原时间所有权复原帧及子帧。
- 同目录临时文件完成后无覆盖发布，只创建新文件。保留选择与历史，不自动绑定，文件不随撤销删除。

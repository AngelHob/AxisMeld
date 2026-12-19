# 顶点色轨道 · 原生几何节点

vertex_key_nodes.create(name, domain, data_type, marker, counts, size) 只创建一个独立的 GeometryNodeTree。调用方负责原网格、隐藏 INT 标记、轨道元数据、将修改器放在栈首、插入关键帧及撤销。sockets(tree, ...) 只读返回顺序固定的 1 至 size 号 RGBA 输入，支持新建未绑定和一个用户两种情况。每个输入可独立设置 default_value、按通道打键。不得以插槽默认色代替调用方采集的原色。

复用 color_link 的 Domain Size 计数与几何切换，以及 subdiv_hole 的严格图结构检查。两个 Named Attribute 的 Exists 在同一几何上按域恒定，通过布尔 AND 后的 Sample Index 固定采样元素 0，取得单值。参见 node_geo_input_named_attribute.cc 与 node_geo_sample_index.cc。原始目标域须非空。两个名字均存在且点、边、面、面角四项计数分别相等才使用 Store Named Attribute 的输出，否则 Switch 直接输出输入几何。Index Switch 以标记值为索引，0 号链接原色，1 至 128 号为裸颜色插槽。仅 1..size 内的槽位写入求值几何，BYTE_COLOR 由 Store 原生转换。未选成员不往返转换。

创建与解析共用一份图描述。解析要求专用树标记与传入 marker 相同、接口精确、所有节点名与类型、参与求值的配置、常量、插槽位置和链接均符合，拒绝静音、额外节点、驱动和多用户树。允许用户调整节点位置与颜色值。新建失败仅移除本次创建的无用户树。

适用边界为本地网格修改器栈首。Named Attribute 的 Exists 只查名称，无法证明同名重建后仍是原层，也无法自动识别同名顶点组、同计数重排或同名改域改类型。调用方应在管理入口检查数据、域、顶点组冲突、元数据和动画路径。专用标记与图结构用于拒绝误用，无法证明用户完整复制的图具备唯一身份。未做编译或宿主验证。

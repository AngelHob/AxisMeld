# M97 分离共边时的成员身份与角属性

只构造两个相接的四边面，A 为 (0,1,2,3)，B 为 (1,4,5,2)。选 B 后执行原生编辑模式 Separate Selected。原物体保留 A，新物体承接 B。预计六个顶点和七条边分成两套四点四边，端点 1 与共边 (1,2) 在两端各有一个真实成员。建立一个点集、一个边集、收两个面的快速集和同名面书签。与 M94 两个不相接面不同，本例同时验证共边和共点被分成两份时的归属。

- 仅用原始 ArtistPoint 编号和逐点坐标识别端点，ArtistEdge 识别边，ArtistFace 和有向环识别面。两面共点的 UV 与 ArtistCorner 向量各不相同。直接对每个 BMesh 的关联环验证，不按分离前的索引猜测。核对 Mesh 与 BMesh 的活动属性和 UV。目录同名的普通用户属性需保存在两物体。
- 按原 token、名称、域和槽位比较每一行，原件不产生新 copy，新件有明确的 copy。核对记录要求的追踪层、实时解析和用户层，单独编辑每一端及同时编辑时都必须取回对应物理成员。只读 members 不得写入目录。保存并在同一进程中禁用文件脚本重开，再查一次。
- 用临时合成场景替代 Maya 读取器的输出，调用真实 direct.validate 和 native_scene.load 生成回执及空目录清单。确认来源文件摘要、节点、批号和清单摘要匹配。原件保留原始凭证，新件不能继承。此项不启动 Maya，不验证 Maya 文件解析或外部回写。
- Windows 运行 python tests/python/axismeld_partition_boundary.py --blender <exe> --output <新目录> --fixtures <主树 tests/python>。后台单线程、私有桌面、独立配置与缓存、禁用自动执行和联网。查看 states.jsonl 的阶段、逐端实际值及 failures，events.log 保留堆栈，result.json 记录监测和摘要。未通过、异常或退出证据不全均失败，不重跑其他分离模式。

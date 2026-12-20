# 分布驱动文字或曲线网格岛

Maya 2026 的 plug-ins/MASH/scripts/MASHconnectToType.mel 将文字壳位置交给分布，再将分布输出接入壳动画变形器。沿用 mashtrails 中关于逐字符身份的限制。此处只接位置子集，操作的是 Blender 求值后由边连通的网格岛，不重新排版、不解析 SVG、不承诺孔、字符、空格、离散笔画、挤出盖面与岛的一一对应。

- MASH > Utilities 的 mash.connect_type_svg 要求活动本地文字或有面曲线，另选一个原有实例或仅点分布。复用 distribution_deform._distribution 和 distribution_cache._sample。按照 displist.cc 的原生填充和隐式成网规则读取 evaluated_geometry().mesh，在确认入口与落地前核对两原件、当前帧、分布和求值点边。菜单阶段只取廉价状态。
- 独立不渲染的空网格带一个 Geometry Nodes 修改器。Object Info 读取两路相对空间求值几何，Separate Components 明确提取文字/曲线的 Mesh。Mesh Island 的最小顶点序对应分布点序，Accumulate Field 算每岛顶点均值，Sample Index 取分布位置，Set Position 只施加整岛平移。影响系数可调。无方向、缩放和时间缓存。
- 连接时要求数量一致。运行期只接受创建时的实例或仅点输出分支，岛数或点数变化不平移。编辑排版仍可能在总数相等时重排索引。若文字或曲线不再输出网格，副本随之为空。切换回兼容输出即可恢复。允许副本和源重叠，删除副本可解除，不改两源的修改器、可见性、选择或原数据。
- 无外部依赖，原生几何节点已提供所需字段。确认后才创建数据，最后链接到场景根，失败回收本次创建的对象、网格、节点树。

# R783 独立副本上的线段与曲线位移

Maya 2026 scripts/muscle/cMuscle.mel:314–345 和 cMuscleDisplace.mel:162、215、270、295、384、452 分开创建控制器、连接系统、接入曲线和逐项或全部断开。AEcMuscleDisplaceTemplate.mel:12–22 包含长度、作用半径、振幅、衰减与着色器。这里只处理原生网格的几何位移，不建立 Maya Shader Network 或贴图连接。

- 创建在游标，以世界 Z 为初始轴的独立线段。控制器用原生 Object Info（相对）和 Curve to Mesh，可切换到一条无厚度、无修改器的开放 NURBS；曲线以自身世界位置为准。没有有效曲线边时使用原线段。断开保留曲线、线段及关联副本，切换对使用该控制器的所有副本生效。
- 控制器加普通静态网格首次连接时建立不渲染的独立副本，再选副本即可接入其他控制器。原件、R776 蒙皮及相关功能的标识与修改器不动。位移副本仅有一个原生几何节点修改器，提供四组控制器、半径及有符号振幅。采用原始局部顶点到控制边最近距离做平方衰减，累加后沿原点法线移动一次。空输入靠 Geometry Proximity 的 Is Valid 屏蔽；作用范围内没有顶点就不会移动，不加密网格。
- 单项断开只清对应引用，全部断开仅处理所选的一个位移副本，保留半径和振幅、修改器及全部物体。禁用跨场景写入、嵌套或共享节点、越权重用已有修改器。确认时重取视区、选区、网格、节点结构及原生输入。失败时移除本次新增的数据或还原输入，外层统一撤销。
- 参考 wrinkle.py 的曲线转边、inner_shrinkwrap.py 的节点形状记录、muscle_bind.py 的网格快照。Blender nodes/geometry/nodes/node_geo_proximity.cc、node_geo_attribute_domain_size.cc 与 node_geo_object_info.cc 提供有效性、边数和相对坐标。原生 Displace 的纹理映射不能直接取曲线最近边，故使用原生节点实现，不需要额外依赖。

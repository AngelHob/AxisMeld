# 选择集折痕赋权

Select All by Type 中 Hook 控制物体和晶格已有入口。Maya SelectAllWires 操作 wire 节点，不能据 DeleteAllWires 对应删除 Blender Curve 修饰器，推断可以选择相同的对象。故处理 CreateCreaseSet。

本机 Maya 2026 的 defaultRunTimeCommands.mel、performPolyCreateCreaseSet.mel 使用 polyCreaseCtx -createSet 并允许输入名称。creaseSetEditor.py 的 newCreaseSet 另有 creasePartition、forceElement 和 creaseLevel。Blender 的 transform_convert_mesh_edge.cc 和 transform_convert_mesh_vert_cdata.cc 使用 EDGE/FLOAT crease_edge 与 POINT/FLOAT crease_vert，交互式折痕工具已经存在。

Edit Mesh 的 Create Crease Selection Set 只将当前单域点或边保存为普通组件选择集。使用既有 component_set 的 CREATE 入口，保留其目录、拓扑跟踪、去重、重命名、增删、撤销以及发布处理。创建不改现有折痕。Windows → Modeling Editors 原 Crease Sets 行打开同一窗口的赋权页，按令牌明确选择一个已有点集或边集、查看成员和当前值、显式应用 Blender 0 至 1 的绝对折痕值。可以再次打开调权。没有同名第二目录或持续驱动，不自动互斥或清除其他集合的值。重叠成员以后一次显式赋值为准，集合增删不改折痕，删除集合保留权重。不冒充 Maya 的专用节点与分区。

限可写单用户、单物体的普通网格编辑视区。选择集从公共 API 解析全部与可见成员，不按名称匹配，不回选或改选，拒绝隐藏、跨对象、不完整、混合域、失效的集合。已有同名错误类型、域的数据不能覆盖。仅必要时补建 Blender 原生层并恢复活动属性名称。写前复核来源及选定集合的成员和原权重，失败回滚，恢复不完整必须保留撤销步骤。目录仅存已有普通组，弹窗缓存不入文件。

待整合移除 CreateCreaseSet 旧灰项。待验包含点边分别创建与重复赋权、混合原权重、集合更新后重新赋权、其他组及既有活动属性、成员隐藏或损坏、同名冲突、取消、一次撤销和菜单热盒文案。本阶段不执行验证。

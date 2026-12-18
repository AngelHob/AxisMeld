# 对两个端面安全桥接

Maya 2026 的 contextPolyToolsFaceMM.mel:316–323 用 BridgeEdge 与 BridgeEdgeOptions。polyBridgeFaces.mel 要求同一物体、提取两侧边界、删除面再桥接。Blender editmesh_tools.cc 的 edbm_bridge_edge_loops_for_single_editmesh 在面模式也先删面，明确记录 #123405 中失败后原面可能已消失，甚至仍返回 FINISHED。保留原 mesh.bridge、BridgeOrFill、现有 BridgeEdgeOptions，不把已有的边桥接参数框当作面命令。新增 mesh.bridge_faces 和 mesh.bridge_faces.options 专供 Shift 右键面入口。

仅单一可编辑单用户无修改器网格的纯面选择，恰好两个独立、等边数、凸且平行相向的平面端盖（3–64 边），各自必须有完整同向邻面，不能是两张孤立面。端面外点须严格在间隙外，不允许有跨隙旧边。局部视图、面独显、隐藏、镜像、自动合并、形态键和不安全数据沿用楔形面保护。跨多个物体或多面片区域、同一壳体直接打孔和任意空间弯曲桥接暂不支持。

复用楔形面原生编辑副本事务。只有临时 BMesh 使用 DEL_FACES_KEEP_BOUNDARY、bridge_loops 与可选线性 subdivide_edgering。不合并顶点，不在原网格预删面。主行按最短配对零插环，方块提供插环数量 0–32 与原生配对偏移（顶点步数，非角度）。确认前核对目标和面角序。配对后检查两端轮廓按同一顺序一一对应，沿全长检查内插轮廓的凸性下界，拒绝过大扭转。若边数为 n、插环数为 k，预期净增加 nk 点、n(2k+1) 边、n(k+1)−2 面。检查旧面保留、新带四边形、方向和邻接，选中新带。失败释放副本，成功外层一次撤销。沿用原生邻面属性传递，不承诺删除的端盖面标签保留。

待集中验收同网格相对的立方体端盖、不同尺寸、偏移方向及插环，拒绝单片、全选、邻接、互穿、反向、位移过大或折叠、隐藏与过期弹窗。确认失败保持原几何和选区，成功单步撤销，原边桥接和楔形面不回退。本轮未编译或测试。

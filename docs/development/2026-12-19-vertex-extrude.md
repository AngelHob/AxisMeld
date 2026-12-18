# 顶点挤出 · 连续侧面

Maya 2026 的 contextPolyToolsVertexMM.mel 第 28–36 行与 defaultRunTimeCommands.mel 第 11312–11322 行将点域动作交给 PolyExtrude 与其选项。[挤出说明](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-0026EDC2-E6F7-4C57-A22F-CA6D440CE4AD) 指定底部宽度、沿原点法线的移动距离和沿程段数。[polyExtrudeVertex 参数](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/polyExtrudeVertex.html) 默认局部单位，底宽与长度默认零。本入口直接生成实体侧壁，默认 0.1、0.2 和 1 段，宽度具体取原点沿各邻边截取的距离。仅允许正长度，提供参数框与单步撤销，保留现有孤立点挤出命令。

原生 BM_edge_split 沿辐射边截出第一圈，BM_face_split 在每个面内连接相邻截点，原尖顶沿初始法线移动。其余各圈在新三角扇的辐射边上等分后连接。单个 n 价点的 d 段操作净增 nd 点、2nd 边、nd 面，原点仍为选中尖顶。原生插值沿用现有自定义数据规则，不额外写任何属性。只在 EDBM_redo_state_store 创建的独立 BMesh 操作，通过局部朝向、流形和计数检查后再交回编辑网格。取消对话框不动几何，失败丢弃临时拓扑。

仅单个本地单用户编辑网格、单点选择域、普通视图。拒绝形态键、多精度位移、共享面、边界、非流形、隐藏邻域、非凸或退化面、宽度达到最短邻边一半。每次不超过 4096 个顶点、32 段，单点邻边上限 64，新增点上限 262144。选点可多处独立展开。不能保证与远处其他几何不相交，未提供场景碰撞求解、历史节点或实时拖动。选项确认时对照对象、网格、计数与选点序号，再按当前局部几何重做安全判定。

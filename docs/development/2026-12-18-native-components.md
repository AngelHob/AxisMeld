# Edit Mesh 三项受限原生操作

根据 [Autodesk 2026 Edit Mesh](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-8FF5F5FC-2065-438A-AFC8-65A17FA7842F.htm) 的 Detach、Flip Triangle Edge、Delete Edge/Vertex 定义，保留原 Blender 独立命令，新增三个单独的 EDIT_MESH 入口。mesh.flip_triangle_edge、mesh.detach_components、mesh.delete_edge_vertex 分别对应 axismeld.m3_ 加末段。无参数，外层一次 UNDO，内部一次 EXEC_DEFAULT 且不额外压栈。poll 和 execute 重新核对，不临时改动选择或隐藏。

仅单编辑网格、单用户、单选择域、无局部视图。用 count_selected_items 的 BMesh 计数核对选择闭包，含隐藏选项。优先从活动元素沿选区找相连成员，最多 256 项。无可用活动元素时只在对应域不超过 4096 项时查找。拒绝不相连、多余选中、隐藏邻域、非流形与不一致绕序。此范围优先保证菜单刷新不按全网格扫描，不替代原独立批处理命令。

- 翻边仅单条双三角共享边，邻域须有四个不同顶点，另一对角线不存在，两个对角线均能在局部投影分隔相对点。派发 edge_rotate(use_ccw=False)。
- Detach 单共享点用 edge_split(VERT)，单个连续面片有相邻未选面时用 split。共享边用 edge_split(EDGE)，仅无分叉的连续链或环，开放端保持在网格内部。bmesh_core.cc 的 bmesh_kernel_vert_separate__cleanup 会焊回同端点重复边，所以单边不能报成功。多域与不确定几何不派发。
- 删除仅单个内点或一条双面共边。点须有完整单扇面环，移除后外围顶点不重复且无现成重面。边须两面仅共享本边，保留外边界点，避免默认 use_verts 误溶二价边界点。拒绝会消掉额外内角的二义情况。使用 dissolve_verts 或 dissolve_edges，禁止边界撕裂与额外切面。
- 验收建议用行优先 5×5 点平面。12 为内点，(11,12)、(12,13) 组成内部链。单点断开、面片断开、链中点分裂且两端保留。删 12 应合为八边面，删一条双四边共享边应合为六边面，外边不动。另取一对共边三角验证新对角线。每项核对一次撤销、重做及拒绝时零变化。候选阶段只读核查，不执行宿主。

参考 editmesh_tools.cc 的 edbm_edge_split_exec、edbm_split_exec、edbm_edge_rotate_selected_exec、edbm_dissolve_verts_exec、edbm_dissolve_edges_exec 及 bmo_dissolve.cc。标记与派发仅限交互层，无法证明 Maya 历史节点或所有输出选择相同。

开发窗口验证了六个有效输入和四个拒绝场景。新对角线、删点八边面、删边六边面、脱离点数和边数符合预期。双四边、隐藏邻面、边界删除和孤立单边脱离不执行。未逐项验证撤销和重做。

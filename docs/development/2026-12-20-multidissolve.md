# R278 多选 Delete Edge/Vertex

本机 Maya 2026 others/performPolyDeleteElements.mel 按当前选择域将整组交给 DeleteVertex、DeleteEdge 或单独的 deleteFace。沿用本工程 2026-12-18-native-components 的点边入口 mesh.delete_edge_vertex，面域不在本命令中删除。保留原单项路径、Detach、Flip、独立 Blender 溶解命令及键位。Shift 右键点环西南沿用此命令，边环西南已有独立 mesh.dissolve_edges，保留原行为。

Blender editmesh_tools.cc 直接把选中的边或点传给 bmo_dissolve.cc。后者按元素逐一合面，因此仅放行输出可在执行前独立确定的组合。多选限定一个单用户编辑网格、非局部视图、单域、最多 256 项。与原入口一致，核对选择计数、隐选、邻面和外围顶点扇区。小域直接收集，大域从历史中获取种子并沿选中边遍历，无法确认完整性则让用户用原生入口。避免菜单轮询时扫描全模型。

- 多内点各自需要完整不重叠的相邻面扇、无重复外围点，拒绝选中相邻边和同一面上的多点。
- 多内边每条拥有两个不同且只共享本边的面，每面只参与一次。允许分离内边及非分叉连续链或环。链中点须为内部四价点，端点不溶解，不扩展到边界边。原 use_verts=False 保留二价点。
- 在操作前检查已有重面和本批可能生成的重面，任一不合格即拒绝整组选区。保持一次原生调用、一次撤销，无逐项改写、无临时选择或新键位。保留原生合面的非平面插值及属性处理规则。

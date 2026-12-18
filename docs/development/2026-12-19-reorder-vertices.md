# 三点重排顶点副本

Maya 2026 的 contextPolyToolsVertexMM.mel 在 meshReorder 插件可用时提供 ReorderVertex。performPolyReorderVertex.mel 清选后开工具，中文 meshReorder.pres.mel 要求连续三点同面。[Autodesk meshReorderCmd 示例](https://help.autodesk.com/cloudhelp/2016/ENU/Maya-SDK/cpp_ref/mesh_reorder_2mesh_reorder_cmd_8cpp-example.html) 与 [meshMapUtils 示例](https://help.autodesk.com/cloudhelp/2016/ENU/Maya-SDK/cpp_ref/mesh_reorder_2mesh_map_utils_8cpp-example.html) 给出遍历方向。这里根据语义独立实现，不复制 SDK 代码，也不承诺不同版本插件的所有索引一致。

使用 Blender 已有点选历史。仅当恰选三点、按序沿同一面连续且起始面唯一时可确认。按指定方向环绕首面，依次跨边，以下一面上的反向共享边起步，迭代深度优先，顶点首次访问即分配编号。拒绝松散、多壳、隐藏、非流形、退化及原顺序不变的输入。原生 Sort Elements 的活动顺序模式只涉及所选元素，不能完成全壳遍历。这里只在私有编辑网格副本上用 BMVertSeq.sort 调用 Blender 的 BM_mesh_remap，刷新点索引。保留原面顺序、绕向、边与角数据，不另建编号属性。

命令 mesh.reorder_vertices 必须走确认框，标注原三点和副本的 0、1、2。确认时重新取来源和几何、选择、变换快照。只接受单个静态本地网格，拒绝共享、修改器、动画、父级、约束、形态键、自定义法线、物体材质覆盖及带组件追踪或面书签目录的输入。保留原件与所有外部引用，另建 Mesh 与 Object，沿世界 X 错开，不继承原件自定义 ID、物体级分组、直传身份、绑定、动画或渲染可见性。复制几何层、材质槽、顶点组定义与权重，原始点随相同的几何位置携带数据。保持编辑原件；完整构造后才链接，失败只收回本次新建项。沿用 UNDO 和编辑态新增 ID 的原生 memfile 路径。

待统一实机观察。相邻两面反向三点分别检查点坐标与整型艺术家编号、组权重、面绕向和材质。取消、切目标、三点非连续、形态键和集合样本不得新增物体。确认后一次撤销仅移除副本。

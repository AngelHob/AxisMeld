# 逐组件变换

Maya 2026 的 contextPolyToolsVertexMM、EdgeMM、FaceMM 使用 MovePolygonComponent 和 MovePolygonComponentOptions。performPolyMove.mel 分派 polyMoveVertex、polyMoveEdge、polyMoveFacet，边可选中点、起点、终点。保留原 W/E/R 和 Move Along Normals。Blender 的 transform_mode_shrink_fatten.cc 沿顶点法线偏移，transform_convert_mesh.cc 的独立中心按连通岛计算，均不能单独表示每条边的端点枢轴。

新增 mesh.transform_components 和 .options。主行打开数值确认，选项额外给出局部方向说明。两处共用操作器参数及原生撤销，禁止命令历史重放及无确认执行。首选法线偏移。单个点无自身旋转半径，只提供位移。边或面分别围绕自身中心旋转、等比缩放或位移，边也能以 BMesh 存储顺序的首末端为中心。边不支持沿自身轴空转。

复用 Blender BMesh 和 mathutils。对象空间下 Z 是点法线、面法线或垂直于边的端点合成法线（参考 BM_editselection_normal），X 是点法线的稳定正交向量、边首端至末端或面原生切向，Y 为 Z × X。方向与 Maya 纹理切线、手柄和历史节点无一一对应，不提供随机或软选择。面中心取顶点均值。无全局轴向、枢轴、工具或模式切换。

只处理单一可编辑本地网格的纯域选择。拒绝组件共用顶点、隐蔽邻接、局部视图、镜像、自动合并、比例编辑、形态键及无可靠方向的目标。捕获窗口、视区、对象、组件、坐标与方向，确认时重读并比较，完整预计算再一次更新。异常还原坐标。极端数值仍可能造成自交。

主行与选项按域共享本次会话上次成功应用的数值，不保存目标、坐标或窗口。取消及无变化不更新。待验三域多组件独立方向、边三种中心、共点拒绝、取消与目标变更、单步撤销、工具设置不变及各菜单路由。开发期未运行。

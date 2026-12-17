# M41 单视窗组件独显的只读面域

基线 1ca2137a693。依据 Maya 2026.2 的 maya-components-20261218/panel01/result.json，Patch 点 14 对应面 6–7、11–12，边 15 对应面 1–3、6–8，面 7 只对应自身。点环与边环均为 1–3、6–8、11–13，非连续面 6 和 8 保持分离。

## 接口约定

ED_axismeld_isolate.hh 提供 blender::ed::mesh::isolate 下的 from_selection(bm, select_mode, r_mask) 及 from_faces(bm, faces, r_mask)。前者只接受 ToolSettings.selectmode 中单一 SCE_SELECT_VERTEX、SCE_SELECT_EDGE、SCE_SELECT_FACE，数值分别为 1、2、4。BM_FACE 为 8，不能直接传入。后者只接收同一网格、同一拓扑版本的本地面序号，允许重复。对象、视窗、编辑笼与原网格的映射证明均由调用方管理。

- 从选中可见点或选中可见边的两端得到种子。逐面检查是否触及任一种子，只展开一次。面域只取所选面。边界闭包包括每个入选面的全部边、点。不会继续沿新增边点扩张。
- 忽略隐藏种子、隐藏面以及边界有隐藏元素的面。不显示没有面贡献的孤点和纯线。以上是保守显示策略，未对 Maya 的隐藏和孤立特例作额外推断。
- Success 返回 faces、edges、verts 三个位图，长度各等于对应 BM 总数。Empty 表示无可显示面，MixedMode 表示多域，UnsafeMapping 表示无效模式、越界、索引或缓存矛盾。非成功均释放旧输出，禁止把失败视作显示全部或沿用上次结果。

## 只读及失效边界

要求有效、生命周期稳定、当前无并发写入的 BMesh。遵循 bmesh/intern/bmesh_mesh.cc 的 BM_mesh_elem_index_ensure_ex 零偏移遍历顺序。clean 域逐项核对 header.index，存在且 clean 的查找表另以 BM_*_at_index 核对。dirty 表不读。dirty 顶点或边只在调用内建立指针到遍历序的映射，面直接按遍历序。绝不调用 ensure、flush 或改写隐藏、选择、历史、标志、索引、属性。当前 dirty 时必须按遍历序消费，禁止直接使用旧 header.index。处理耗时预期与点边面、面角和输入列表总量线性，常态额外空间为位图，dirty 域另需线性临时映射。该计算用于捕获或刷新，不放入每帧绘制。

不从相同数量推断拓扑未变。修改、重排、撤销、切换对象或离开编辑模式时，调用方必须使旧映射失效并重新证明。隐藏变动要重算可见闭包。显式点击与框选仍可通过现有操作器提交真实选择。输出不能直接索引带拓扑变换的评估网格。此层不安装绘制或拾取钩子，不写共享状态。

## 独立验收与集成建议

用真实 BMesh 网格分别验证点、边、面与非连续面闭包，检查隐藏、孤点、混合、越界、dirty 索引与旧表、clean 矛盾、选择历史和重算一致性。构建由集成方执行。建议 editors/mesh/CMakeLists.txt 的 SRC 加入 axismeld_isolate.cc，editors/include 清单若枚举则加入头文件。WITH_GTESTS 下沿用 blender_add_test_suite_lib，测试源为 tests/axismeld_isolate_test.cc，沿用本目录 INC、INC_SYS、LIB 并链接 bf_editor_mesh。

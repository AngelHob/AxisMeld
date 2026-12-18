# 少量新增顶点后的整代身份核实

M141 的 edit-million-before01/summary.json 在一百万点反序后，Anchor 和 Work 的 members 分别耗时 44.68、53.78 毫秒。细分唯一一条边后分别为 9670.13、10104.47 毫秒，重开后为 9860.21、9466.24 毫秒。三阶段的每组成员计数、摘要一致。现有记录没有逐函数采样，下面按代码路径解释，不能由此推断候选耗时。

## 为什么点数仅加一也会换路径

- component_evidence.resolve 的 V1 要求原数等于现数，细分后转 component_tracking.resolve，在 Python 逐个访问 vert[layer]。V2 的 ReadBatch._base 进入 _identities，同样因数量不同而绕过 _bulk_identities。两个慢分支都会物化 Python BMesh 包装。即使细分后仍在百万以内也会发生。
- _native_read 和 bmesh_py_types.cc 的 bpy_bmesh_axm_read_v1 还同时检查当前点数。百万加一时现成通道无数据，放宽 Python 条件仍需整代逐点取值。不能直接调用 _bulk_identities，它按原数读取，可能遗漏末尾，而且 _vector_ids 要求所有点都有互不重复的原身份。该函数也被 component_sparse 和 component_mesh_points 的完整代校验调用。

## 建议接入

1. 保留 _axm_read_v1、_axm_point_selection_v1、_axm_labels_v1 的边界不变。在原生入口抽取共用取点字节的内部函数。增加独立只读 _axm_descendants_v1(name, total)，只接受原数为精确整数 100000..1000000 且当前多 1..4096 个点的有效编辑网格。4096 是候选工作量限额。沿用主线程、有效包装、精确小写系统点层名、CD_PROP_FLOAT3、大小及迭代数量校验。禁止传 None 取拓扑，按完整遍历序拷贝 12*current 字节。没有能力时沿旧路径。若 current 仍不超过百万，直接用已有 _native_read 读取，老宿主也能受益。
2. V1 仅在 domain 为 POINT、有效 wrapped、原总数和增量符合上述界限、有匹配的读取入口时也允许走 ReadBatch._single；保留原等长分支。V2 保持原 resolve。将候选 _descendant_ids 插入 component_evidence.py，在 _identities 原等长分支之后、标量之前，仅 original=False、4 字节无符号数组、小端、相同数值界限、wrapped 且读取通道可用时调用。返回 None 才走旧标量，损坏的有效长度数据抛 IDENTITY，不能退回尝试另一种解释。若严格只加速点组，可将此调用置于 ReadBatch._base 的 record['domain']=='POINT' 分支，仍在 layer 存在后调用。共享 ReadBatch 的键不变。不得绕过 _inputs、_approve、_check_shape、目录封套、数量和签名核验。
3. 跟随 tracking._decode，所有点均要求 x/y 在 [-2048,2047]，z 为有限正数。只有整数 x/y 且 z=x*x+y*y+1 的才是原点候选。非整数或正高度不符的点是旧语义的插值点，保留原位置并记 _LIMIT；与原点坐标无关。原点候选数必须正好为 total，复用 _vector_ids 解盐、拒绝越界和缺失或重复。总数正确但原身份被完美伪造替换的情形，旧协议本身无独立判据，不扩展信任。original=True 仍拒绝任何插值点。
4. V1 的 _single 只匹配 ID<count，自然跳过哨兵。V2 先保持 _point_members 原本的标量过滤，避免对哨兵进行位图索引。若实测仍需优化，仅对已验证的 ReadBatch 返回另做有界布尔索引，不能改变现有 _point_members 对外部输入的保护。后续复用现有 axismeld_dense_edit.py 对照即可，不新增宿主夹具。

## 会被错误改动破坏的已有约束

- axismeld_native_topology.upper_bound 要求 1000001 时 _axm_read_v1(None) 为 None；axismeld_point_selection.upper 同样保护其选区入口。point_recall.identities 对普通 BMesh、增点及原数 1000001 检查 _bulk_identities 不得调用。
- axismeld_component_labels_test.test_out_of_range_id_and_interpolant_do_not_index_bitmap 对额外一项与哨兵明确禁止 unpackbits；直接改数组索引会失效。畸形位图仍先由 _decode 拒绝。V1 原有错误顺序是缺层、身份、摘要、形状，不能把损坏身份先变成可进入回退的 ORIGINS。
- 仅靠 seen.all() 在有额外元素时无法排除重复原身份。仅取前 total 项还会放过末尾的非有限值、零高度和重复原点。仅按 z 不匹配判断派生点则会吞掉越界或无效数据。严禁按新增点都在末尾的假设标记身份。

# 编辑网格复制与活动属性

## 证据与路径

M123 的 separate-plain-inspect01 和 separate-tagged-inspect01 分离前记录表明，原件的 ArtistFace 分别位于 BMesh 索引 1 和 4。无用户 Mesh.copy 副本相同索引在普通存储上分别读成 position 与 .select_poly，ArtistFace 在副本索引 9。M123 的分离专用保护不能覆盖其他复制入口。

- mesh.cc 的 mesh_copy_data 为副本创建新 runtime，通常仅 NO_MAIN 来源保留编辑结构。拷贝 attribute_storage 以后，一旦不再持有 BMesh，须以源活动名在目标存储重新定位。attribute.cc 的 BKE_mesh_active_attribute_storage_index 已在物体模式退出和文件写入附近用于两种顺序之间的映射。原生 Mesh.copy 不应因此提交未保存的编辑或新增原来未复制的层。
- mesh_convert.cc 的 mesh_new_from_mesh 走 BKE_id_copy_ex，普通原物体、请求保留所有层的原物体及求值物体的输入不同。BKE_mesh_new_from_object 在返回前还显式移除 edit_mesh。保留编辑运行时的中间副本，不能提前改用物体属性序。若属性顺序改变，应在脱离 BMesh 时按目标能持有的名字定位。另旁观 Object.to_mesh 临时结果。
- object_add.cc 的 object.axismeld_duplicate_from_edit 经 editmode_load 写回原网格几何后在编辑状态复制数据。该用户操作应产生独立、包含当前编辑层的普通 Mesh。AxisMeld 烘焙历史仅允许物体模式，内置 FBX 常规导出也会先尝试退出编辑，不用它们代替本例。

## 观测

每种状态使用独立的两面网格。existing 是原有 ArtistFace，edit 是编辑态新建 EditFace，none 是显式 active_index=-1。进入编辑后先做直接 copy，再从原件及求值对象取网格，最后执行编辑模式“复制整个物体”。所有路径核对活动名、索引和用户层值。直接 copy 与保留所有层的原物体路径使用原有存储，不要求出现 EditFace。其余转换按结果实际持有的层判断，未复制活动层时必须无活动属性。整物体复制必须包含当前编辑态新增层，不改源活动名。旧版样本不在错误副本上执行模式切换、BMesh 写回、分离或保存。只读采样后释放未关联结果。

运行 python -B axismeld_copy_active.py --blender <程序> --fixtures <仓库/tests/python> --output <新目录> [--case existing|edit|none|all] [--baseline]。默认验证三组。--baseline 只用于记录旧版直接拷贝的错位，不执行整物体操作，要求 existing 或 edit 中至少一个实测错位且无活动层对照正确，不算候选通过。各次对象转换的差异在 states.jsonl 和 result.json 单列，禁止根据名称位置猜测属性是否存在。

## 首个基线与修复边界

在 copy-active-before01 中原件位于编辑模式，直接副本读到 position 而非 ArtistFace。随后对原始物体调用 meshes.new_from_object 时，mesh_new_from_mesh_object 将原物体交给了仅接受求值物体的 BKE_object_get_editmesh_eval_final，触发 object.cc 第 4479 行原生断言。进程中断，后续路径没有运行。旧版本的 --baseline 之后仅观察直接复制，避免再次调用该错误路径。

常规拷贝中仅当目标脱离编辑网格时，用既有的活动属性对照函数映射到存储序号。只有求值物体可取最终求值网格，原物体继续走原始数据副本。返回独立结果前，如果仍持有编辑网格，先核对活动名再断开。不得通过关闭断言、强制退出编辑或强制刷新用户数据规避。

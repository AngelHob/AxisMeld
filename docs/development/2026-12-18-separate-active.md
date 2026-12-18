# 分离新网格时的活动属性索引

## 证据

join-scale-before01/events.log 显示 setup 已结束，随后 mesh_separate_loose → mesh_separate_arrays → BM_mesh_bm_to_me 在 bmesh_mesh_convert.cc:1962 断言 allow_procedural_attribute_access(attributes_active_name)。尚未进入 Join。函数在 1672 行先取目标网格旧活动名，清空几何并转换后才恢复。此日志不能证明具体命中的内部名称。

attribute.cc:683–724 在编辑状态以 BMesh 各域自定义层顺序解释活动索引，在非编辑状态直接下标访问 AttributeStorage。editmesh_utils.cc:309–338 进入编辑按名称恢复，component_sets._finish 建层后也按名称恢复，索引变化本身合法。editmesh_tools.cc 的 mesh_separate_arrays 和 mesh_separate_tagged 使用 add_duplicate 创建目标，普通主库网格副本不沿用原件编辑缓存。若沿用编辑索引读取旧物体存储，可能命中内部名、普通错误名或越界。后续 partition.finish 不能防止更早的断言。建议在两个转换入口保存源活动名，使临时目标避免解释旧索引，转换后按可访问名称恢复。保留无活动属性的语义。

## 验收

使用两个互不相连的双四边形条带、ArtistPoint 和 ArtistFace。默认 ArtistFace 活动。plain 走相同选区步骤但不建任何目录。tagged 依次添加全选面、子集面、底边快速集和同名全选面书签。逐步记录对象态、进入编辑、每次选择和建层、紧邻分离前、分离后混合状态和全部退出编辑后的活动索引、实际 RNA 名称和枚举顺序。仅比较真实活动名，索引只作证据。分离后确认两端用户值和预期目录角色，避免只验证未崩溃。

--inspect-only 到分离前停止，在每个编辑阶段复制一个无用户 Mesh，记录其物体存储顺序和索引，再立即释放。该副本仅用于区分索引解释，不声称捕获 add_duplicate 内部实际状态，不执行已知有风险的分离。正常验收不创建探针副本。仅在修复后的候选运行实际分离，默认 LOOSE，可用 --separate SELECTED 覆盖另一入口。每次只运行一个独立后台私有进程。

运行 python -B axismeld_separate_active.py --blender <程序> --fixtures <仓库/tests/python> --output <全新目录> --case plain|tagged [--inspect-only] [--separate LOOSE|SELECTED] [--active ArtistFace|ArtistPoint]。输出 states.jsonl、events.log、result.json。

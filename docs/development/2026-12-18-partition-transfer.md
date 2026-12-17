# 分离及复制后原文件回写的面书签边界（M108）

既有 axismeld_face_bookmark_bindings_test.test_partial 手动移除成员并调整总数，未保留独立新件。axismeld_partition_boundary 关注分离后本地成员。两者之间还需验证仍有相同令牌的映射外新件时，完整导出与仅选原件回写使用不同的成员范围。

## 验收预期

合成来源 A+B 共享一个面书签。B 两个独立三角面，可只把成员整个移动到新件，或两端都保留成员。另一路复制 A。先做无变化和只改书签名称的正对照，须能产生原样副本及具备来源哈希、旧名和两份拓扑证明的独立书签请求。

- 新件无来源，包含新件的整场景回写与仅选新件均拒绝。选中分离后 B 原件时，原始拓扑摘要不匹配，须改用新建导出。
- 仅选 A 并改名，允许对该对象的编辑。所选以外仍有同组新件，不能用剩下的成员覆盖原场景书签。须有 PARTIAL_OR_COPY 和 SOURCE_SET_RETAINED。复制后仅选未改动的 A+B 同样不可覆盖，原样副本分支也须保留提示。
- 按新场景完整导出时，实际几何归属决定面成员。整移时 B 不再是成员，两侧都有时 B 和新件均需计入。仅导出原件须整组跳过，不能导出残缺书签。
- 原目标已存在时 direct.write 必须拒绝，不能发布到原路径。新件不会通过回写自动加进原场景。Maya 端在 maya_direct.py 调用 component_bookmarks、staged_component_bookmarks 和 verify_component_bookmarks 保护未修改的面组。

## 离线边界

执行 python -B -I -X utf8 axismeld_partition_transfer.py --fixtures <主树/tests/python>。复用内存三角网格和真实组件证据，调用实际分片、复制身份、绑定、筛选和 native_scene.save。模拟 Blender 网格捕获及文件入口，用拦截器记录待交给宿主的载荷和原样复制路径。禁止打开或写入外部文件，禁止调用原生转换器。覆盖 .ma 与 .mb 路由，不验证 Blender 原生切割、Maya SDK 读取和文件重开。


## 导出反馈

同场景但不在本次绑定范围内的副本也会触发 PARTIAL_OR_COPY。中英文反馈需要同时覆盖未纳入本次导出的成员和重复绑定，保留具体组名、原件保护与原样副本提示。需要新件时，在完整选择下另存新场景。

# M47 面书签的原生编辑历史与复制

基线 1ca2137a693。沿用 component-bookmark-storage-20261218/work/design.md。只读能力 bpy.app.axismeld_face_bookmarks 由 bpy_app_getsets 注册为 True，未加入 PyStructSequence 固定字段。它仅声明二进制具备原生历史与复制入口。Python 写入仍须确认配套脚本和隐藏 RNA 字段，不代表绘制或 Maya 导出能力。

## 角色和所有权

- Object 的系统属性 axismeld_component_sets 与 axismeld_face_bookmarks 分别使用 AMCS1: 和 AMFB1:。不读取普通自定义属性同名值。缺失是有效状态。错误类型、前缀、未知面目录和空字符串不能作为缺失处理。旧快速集仍按既有 Field.matches 识别，避免为原有不限长度数据引入合并器的短目录限制。
- 面书签与合并取证共用有界 JSON 阅读器、五元行、版本及结构校验和规范字节回写比对。与 Python 约定 UTF-8 含前缀小于 4 MiB、最多 8192 行、非空、仅 FACE、禁止 group。结构校验不替代 Python 的摘要、跨目录排他和几何求证。既有合并仍只对 AMCS1 生成凭据，AMFB1 不写 mergeCenter 或 mergeTriangle，不额外执行合并。

## 原生历史

editmesh_undo.cc 为每个 Mesh 的编辑代表和原来入选的本地共享参与者保存一对目录。保留实际缺失，复制 IDProperty 并分别统计与释放，未知字段阻断恢复。恢复前检查同一 Mesh 的代表和所有已记录参与者，验证 Object 仍指向同一数据，存在任一所有权冲突时整组目录均不写入。Blender 原生几何历史仍恢复，异常目录和几何可能脱节，此时必须由上层拒绝无证明成员。原 AMMP1 仍由 Mesh 独立保管。只在对应目录变化时保护活动属性名，包含仅别名变化。跨 MemFile 只保留 Mesh 会话号和名称。不得持有旧 BMesh 或变更全局历史。

## 复制

object_add.cc 对只有面书签的原生复制也传入精确的新旧 Object 配对，由 duplicate_identity 按角色决定继承或解除。editmesh_tools.cc 在任一有效目录存在或 Mesh 多用户时继续准备一次编辑映射。多个目录共同走配套 Python 的完整事务。原生稀疏提案仅限单用户且没有面书签字段，写入前、异常回滚前均复核。旧快捷集无书签仍走原快路。未经过编辑器的直接数据复制、旧脚本包和库覆盖不额外推断来源。

## 集成验证

独立检查 bpy.app 解包长度与只读属性。覆盖仅书签、双目录同名、首次增加与末组删除、联动更新和删除、别名反向激活、独立和关联复制、复制面、撤销后分叉、跨 MemFile、合法中文、普通用户同名属性和伪造目录。对比原始字节、活动属性、隐藏层、共享关系和实际成员。覆盖一条非目标 AMCS1 原有稀疏事务和旧版字段缺失路径。无宿主或编译结果前只报告静态核对。

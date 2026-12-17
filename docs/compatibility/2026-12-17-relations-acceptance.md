# Relations · 集合、独立显示与 Maya 文件往返

## 从任务找到入口

- **重新选中对象、点边面或骨骼**。从“创建 → 集合 → 快速选择集”保存。按住空格也能使用快速选择集。到“窗口 → 关系编辑器 → 集合”查看成员，在大纲对象行右键查所属快速选择集。姿态模式使用活动骨架的 Blender 原生骨骼选择集。
- **只看一部分对象**。在对象模式选中物体后按 Ctrl+1，打开当前视窗“显示 → 隔离选择 → 书签”。“为当前对象建立书签”取当前独立显示的对象，之后打开书签即可切回。齿轮提供重命名、更新、删除。相邻视窗和渲染开关保持不变。视图书签另管视角。
- **保留 Maya 原生组**。在独立副本使用 Maya 2026.2 原生直传。可信文件确认后导入，保存为 .blend 并重开后可改名和调整成员，导出到新文件。回写要覆盖原成员和新成员的对象范围。未对照的源组、来源不明和已丢失成员的组不能当成完整集合改写。保留 FBX 备用。

## 开发与验收

同机图形测试串行，使用独立设置、自建工程和私有桌面。后台、真实窗口模拟事件和人手使用各自统计。中间版本编号指本轮独立构建及样件，适用范围按各条记录。历史结果不会改写手工状态。

1. [姿态集合](../development/2026-12-17-pose-sets.md)、[大纲反查](../development/2026-12-17-outliner-sets.md)与[空间键处理](../development/2026-12-17-pose-hotbox.md)。B06 在中英文窗口覆盖创建、回选、逐行编辑和大纲路由。姿态空格 24 组选取、按键与冲突场景，B07 补充原生骨架、可见性和多骨架边界、工具切换与失焦。热盒只在适用的默认事件路径接管，保留改键、输入框和其他编辑器。
2. [Tide07 工程](../development/2026-12-17-relations-workflow.md)的 `b7-flow01` 用三个独立进程执行创建、重开编辑和再重开核对。170 个网格、7 根骨骼和 36 个组件集，按坐标核对 144 次回选，另测 9 次改名、8 次大纲查询和 18 次过期操作拒绝。原始输入未变。这是合成资产，未使用客户工程。
3. [组件拓扑、性能与撤销](2026-12-17-relations-topology-results.md)记录几何、后继、拒绝和 Maya 端的不同计数。真实多切割的两次 Q 确认、撤销、重做与未修改岛屿见[多切割用例](../development/2026-12-17-component-knife-events.md)。B12 解决分支撤销误选隐藏属性，已有数据不需要重建。
4. [Maya 直传](../development/2026-12-17-quick-set-exchange.md)包括[编辑后回写](../development/2026-12-17-set-roundtrip.md)、[新建](../development/2026-12-17-set-create.md)和[来源保护](../development/2026-12-17-set-origins.md)。`d7-roundtrip01` 分别在 .ma 与 .mb 逐格式走七阶段，包含只读原件、原样复制、跨进程重开、改组、部分范围保护和原生 UUID 对照。`d7-create02` 补新建、中文和重复导入。`d10-names01` 通过两个 Maya 进程，分别重开新建、待改名冲突与再次改名三份文件。物体、形状或 Maya 内建节点与组名冲突时使用[受验证的原生别名](../development/2026-12-17-maya-name-conflict.md)，在 AxisMeld 读回原名。不能覆盖其他用户集。
5. [独立显示](../development/2026-12-17-isolation-consistency.md)的 `b12-isol02` 用两个实际视图层验证覆写拒绝、短暂排除与恢复、复制件不掩盖视层缺员及空组选取。上下文层被替换时实际读到未求值原对象的五个错误成员，改按目标层的依赖图读取后与可见性查询一致。[过期菜单](../development/2026-12-17-isolation-source.md)的 `b12-isow01` 使用双视口和两个窗口进程，新建回车、并发改名、错视窗回选、旧接口、重开、撤销和链接库保护通过，未抢占用户桌面。工程前后 SHA-256 均为 `ee4398843f14803cbddca05d08741fdb5d017a36e71ee9047c93a4e3a36de6cf`。[四份真实导出](../development/2026-12-17-isolation-exports.md)没有输出内部书签和标签，保留同名用户字符串。

## 已知限制

- 编辑网格的 Ctrl+1 仍按对象隔离。隐藏面、吸附与拾取属于多种 Blender 编辑路径，未用全局隐藏来模拟单个视窗的隔离。
- [Maya 后台原生对象集](../development/2026-12-17-isolate-members.md)八个阶段共 16 份文件重开一致。Maya 默认复制随组，实例不随组，删除最后成员与显式空组的行为也不同。AxisMeld 的旧书签按对象标记，关联副本可能继承，删除原件又被复制件补足数量时可能无法识别缺员。书签未通过 .ma/.mb 交换。普通对象集、含 UV、实例、嵌套或整物体和组件混合的 Maya 组仍应在原件中检查。
- 没有来源就不会选择旧编号的替身。点合并只在约束内支持指定的双点合并到中心，复杂布尔、重网格及任意多步编辑无法保证。工具、绑定、相机、插件和实际制作设备须用项目副本核对。
- 版本以 Blender 5.4 Alpha 为基础。Windows 包未签名。构建机未找到 OptiX SDK，本轮没有验证 OptiX 渲染。多显卡、实体数位板、带授权的第三方插件和生产文件仍需独立验证。

## 分项复测

按[分配规则](../development/2026-12-17-focused-checks.md)只选改动相关命令，输出使用新目录，避免重复执行相同用例。初始 30 项普通检查通过后，最后三项新增和三项受影响检查作为六项子集通过。测试目录沿用 572 个 ID、555 个当前条目、47 个历史手测结果。新增手测步骤归入 MB-21、PR-04、BAR-10、BAR-12。

```powershell
$exe = $env:AXISMELD_EXE
$maya = 'C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe'
$out = Join-Path ([System.IO.Path]::GetTempPath()) ("relations-" + [guid]::NewGuid().ToString("N"))
python -B tools/axismeld/quickcheck.py --list
python -B tests/python/axismeld_relations_workflow.py --blender $exe --project $env:AXISMELD_TIDE_BLEND --output "$out/tide"
python -B tests/python/axismeld_pose_hotbox.py --blender $exe --output "$out/pose"
python -B tests/python/axismeld_triangle_window.py --blender $exe --output "$out/undo"
python -B tests/python/axismeld_merge_link_conflict.py --blender $exe --output "$out/links"
python -B tests/python/axismeld_merge_proof_io.py --blender $exe --output "$out/proof"
python -B tests/python/axismeld_isolation_layers.py --blender $exe --output "$out/layers"
python -B tests/python/axismeld_view_isolation.py --blender $exe --output "$out/panels"
python -B tests/python/axismeld_isolation_exports.py --blender $exe --output "$out/export"
python -B tests/python/axismeld_maya_quick_sets.py --mayapy $maya --tests tests/python --exchange scripts/modules/axismeld/exchange --output "$out/seed"
python -B tests/python/axismeld_exchange_roundtrip.py --blender $exe --mayapy $maya --seed "$out/seed" --output "$out/bridge"
python -B tests/python/axismeld_maya_name_conflict.py --mayapy $maya --output "$out/names"
```

设置 AXISMELD_EXE 为安装件路径。Tide 测试另需把 AXISMELD_TIDE_BLEND 指向独立工程的 assets/Tide07.blend，保留相邻纹理。Maya 项需要可用的本机 Maya 授权。自动检查不能替代试用者目视和交互反馈。

# Groups · 集合关系编辑与工作流验收

## 快速使用

1. 在对象或网格编辑模式选取成员，从“创建 → 集合 → 快速选择集”新建。按住空格也能进入对应的创建、选择与关系编辑器菜单。姿态模式保留 Blender 的原生选择集。
2. 从“窗口 → 关系编辑器 → 集合”打开侧栏。点击集名查看，箭头选择成员，齿轮可改名、更新、删除。关闭页签时恢复之前的侧栏。查看与筛选不改变选区。
3. “添加”和“移除”取当前视窗选择。行尾 × 只处理当前父集的指定行，可以移除隐藏项。确认框标明对象、类型和数量，取消不改变数据。编辑网格时一行代表一个对象的一种组件。只移除其中几个时，选中这些组件后用“移除”。最后一行需用齿轮明确删除整组。
4. 快速选择集可以跨多个本地网格。回选时一起进入编辑模式。先加入顶点再添加与它相接的边，移除这条边后原点仍在。若在一次选取中边界只是被 Blender 自动选中，不重复存入。证据不足时先核对几何和当前选择，再决定是否用“更新”整体替换。

## 证据和边界

这是基于 Blender 5.4 Alpha 的 Windows x64 试用版。用独立工程和隔离配置测试。图形测试分批串行，模拟事件走真实窗口，不能代替人的手感测试。

- [集合关系编辑器](../development/2026-12-17-set-editor.md)共用[成员操作](../development/2026-12-17-set-members.md)，保留原有对象、独立显示和姿态入口。[按行移除](../development/2026-12-17-remove-member.md)覆盖单父集、非活动骨骼集、隐藏成员、网格局部、整域、整对象和提交失败回滚。骨骼 API 使用原生骨骼集，集合侧栏目前列出对象与网格组件。
- [四孔板对照](../development/2026-12-17-component-production.md)包含 36 组、72 次维护、保存重开和清理。9 种操作共 324 次回选，313 次精确，近处合并后 11 项不具备原始几何参照，保留当前选区。未发现误选或相对于无集对照的原始属性变化。支持的[平面单边二段倒角](../development/2026-12-17-component-bevel.md)有单独限制。不能外推任意倒角、布尔或复杂跨区操作。
- [Maya 2026.2 对照](../development/2026-12-17-repeat-extrusion.md)使用独立的创建和重开进程记录 13 个场景。在同一四边形顶盖上挤出 2、3、8 次后，原点和边留在底圈，顶面集分别含 9、13、33 个面。对照检查实际位置。不同宿主在实例化、删除成员或缺少来源时仍有差异。
- [追踪证据](../development/2026-12-17-component-evidence.md)在相同网格及拓扑上复用点身份。20 万点、32 组纯点选择的点层为 2.4 MB，独立分配为 76.8 MB，均不计目录、面来源和撤销。同进程八对回选的中位耗时为 939.92 和 384.53 毫秒，后者使用[点模式加速](../development/2026-12-17-point-recall.md)。计时关闭全局撤销，单独测试撤销。详见[规模测试](../development/2026-12-17-component-scale.md)。面来源属性由[网格条件](../development/2026-12-17-face-provenance.md)决定。旧文件不批量改写，缺少新证据时不会自动获得新能力。
- [替身与来源反例](../development/2026-12-17-set-replacement.md)拒绝 11 种可识别的替换，不按数组下标或距离猜选。若挤出后溶掉底圈再合并，所留身份、连通与原面来源可以和直接移动完全一样。静态属性不能恢复不可区分的编辑历史。共享网格的对象也共享网格属性。重建、深度编辑或修改器应用后请核对结果。
- [兼容性](../development/2026-12-17-set-upgrade.md)覆盖 Sets 旧件、当前版、Blender 5.3.0 再保存与回读。原生程序有新版文件可能丢数据的提示，仅能说明测试字段通过。使用 .blend 保存选择集。[GLB/FBX](../development/2026-12-17-set-exports.md)检查用户属性和内部字段隔离，不提供跨格式的选择集还原。
- [活动属性](../development/2026-12-17-attribute-undo.md)在创建、清理、原生撤销、重做后都需落在同一用户属性上。仅目录变化时在编辑器按名恢复。[后台环切](../development/2026-12-17-loopcut-background.md)保留有效区域调用，修复脚本缺少区域时的空指针。
- [F8 与热盒](../development/2026-12-17-mode-hotbox.md)对照 24 次从模式切换到空格打开，复核播放状态。另测[文本输入、弹窗、拖动与工具拦截](../development/2026-12-17-hotbox-input-guards.md)，以及[重绘后的集合行](../development/2026-12-17-set-button-identity.md)。没有给全局输入加延迟。

## 本机构建结果

Windows x64 候选主程序 SHA-256 为 `cb0d9982e2035dff084e9dc450facaa96e3e7f23c1b8456a41e9324cd6a620a6`。重新核对构建产物、候选及安装暂存目录中 18 份变动脚本的哈希。C++ 热盒模型测试通过。独立检查 28 项、输入审计和 36 个集合专项单测通过，测试站保留 572 个编号。

- 21 次后台脚本调用完成。另有规模专项、Maya 对照与旧件故障复现。独立 Tide07 工程共 193 个源文件，输入与原件摘要未变。
- 13 次窗口脚本调用完成。同帧和分帧鼠标各 11 例通过，F8 切模式后 24 次空格打开无误播放，16 例输入防护和 180 轮集合撤销重做通过。另以独立窗口跑工具切换，包含原生环切后切换移动工具并一次撤销。窗口均在私有桌面。
- 本机复核目录为 `groups-20261217` 下的 `release-bg06`、`release-gui04`、`tools03`、`accept/scale6`、`maya04` 与 `preflight03`。保留失败样本和修复后的独立结果。各目录为本地测试证据，不放入安装包。

## 复测

从源码根目录运行，Windows PowerShell 使用本地安装件和全新的输出目录。按各脚本的 --help 查看参数。可先执行下列核心回归。

```powershell
python -B tools/axismeld/quickcheck.py
python -B tools/utils/axismeld_input_audit.py --check
foreach ($case in 'component_production','component_replacement','component_bevel','component_evidence','component_extrusion','component_uv','remove_member','point_recall','attribute_undo','loopcut_background','set_exports') {
    python -B "tests/python/axismeld_$case.py" --blender $exe --output "$root/$case"
    if ($LASTEXITCODE) { throw $case }
}
python -B tests/python/axismeld_maya_component_reference.py --mayapy $mayapy --output "$root/maya"
python -B tests/python/axismeld_repeat_extrusion.py --blender $exe --maya "$root/maya/reopen/positions.json" --output "$root/repeat"
```

窗口测试均使用 Windows 私有桌面，按顺序单独执行。

```powershell
foreach ($case in 'editor_remove','hotbox_sets','hotbox_input_guards','hotbox_switch','cleanup_undo') {
    python -B "tests/python/axismeld_$case.py" --blender $exe --output "$root/gui-$case"
    if ($LASTEXITCODE) { throw $case }
}
python -B tests/python/axismeld_editor_remove.py --blender $exe --output "$root/rapid" --rapid --focus
python -B tests/python/axismeld_editor_remove.py --blender $exe --output "$root/focus" --focus
python -B tests/python/axismeld_set_editor.py --blender $exe --output "$root/zh" --language zh_HANS
python -B tests/python/axismeld_set_editor.py --blender $exe --output "$root/en" --language en_US
python -B tests/python/axismeld_component_cycles.py --blender $exe --output "$root/cycles" --rounds 180
```

人工验收沿用 MB-21、PR-04。请继续覆盖真实多屏与高分屏、数位板、原有商业插件和负责人持有的实际制作文件。现有结果均来自独立构造的资产及本机测试环境，未用客户工程。

## 出包与补充回归

[Groups Windows x64 试用版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-groups-preview) · [运行时源码](https://github.com/AngelHob/AxisMeld/commit/488cca6c3491a30f711bd330160b7b982364b1db) · [测试站](https://angelhob.github.io/AxisMeld/)

以同一提交构建主程序、脚本与安装包。清单核对 6,575 个文件。便携包解压后完成九项窗口复测。另在隔离注册表和安装目录核验旧版与重复升级、拒绝受保护路径、损坏包和文件占用、保留自定义快捷方式、卸载与卸载项移除。用上版 Sets 的实际 6,565 个文件升级到 Groups，四个用户文件内容未变。

| 文件 | SHA-256 |
| --- | --- |
| AxisMeld-2026.12.17-Groups-Setup.exe | `5abcd7a867bfe8cc19c7c0f4b4f44026b99ba4dcae542f737b6f7e05766bbb35` |
| AxisMeld-2026.12.17-groups-preview-windows-x64.zip | `6ce8c822f017db40e59e5ce5ba7918b79e0baead8808e8a02345dff119d3498e` |
| 解压的 AxisMeld.exe | `cb0d9982e2035dff084e9dc450facaa96e3e7f23c1b8456a41e9324cd6a620a6` |

从公开下载地址重新下载并完整核对安装包和便携包。站点保留 572 条测试编号和旧结果，更新 MB-21、PR-04 的复测内容。当前为未签名试用版。

发布包另用单一隔离窗口持续测试 601.912 秒，完成 480 轮、1,680 次工具交接、3,360 次撤销、1,680 次重做、480 次取消和 96 次重叠输入。交接耗时 p95 为 40.67 毫秒，进程私有内存前后段中位数为 854.63 和 855.77 MiB。串行图形测试期间监测未见新增驱动事件。本次时长和环境有限，不能据此排除长期稳定性或其他驱动环境的风险。

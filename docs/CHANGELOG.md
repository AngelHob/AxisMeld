# AxisMeld 修改日志

## 2026-12-18 · 窄窗状态提示和交叉验收

- [窗口底栏](development/2026-12-18-statusbar-edges.md)把原生临时消息排在变换数值和操作提示之间，保留顶部按钮。[点击对照](development/2026-12-18-statusbar-click.md)覆盖中文 960 像素、英文 150% 界面缩放和空闲打开信息窗口。
- [工作区回停靠](development/2026-12-18-dock-roundtrip.md)补测常规通道盒和特效属性编辑器同时浮动后分别回收、保存和新进程重开。新增 [Max 混合回写](development/2026-12-18-max-mixed-roundtrip.md)检查同一副本中顶点、物体选择集与重名点集的独立性。

## 2026-12-18 · 3ds Max 既有点、边、面选择集回写

- [原生工作副本](development/2026-12-18-max-component-sync.md)支持更新本批导入、来源可核验的单用户 Editable Poly 命名组成员。只改组件集、不改几何也会保存并重开验证。另存副本，不覆盖原件。
- 保留完整原组名。界面分别显示物体改动和组件集更新数。新建、改名、删除、旧版导入、隐藏或共享网格等不满足条件的组保留跳过提示。[原生验收](development/2026-12-18-max-component-write.md)同时核对未改组、预选、隐藏与拓扑。

## 2026-12-18 · 3ds Max 原生组件集读取

- [原生 .max](development/2026-12-18-max-component-read.md) 导入可把受支持的 Editable Poly 的点、边、面命名选择集转成本地组件集。同一物体不同域重名、不同物体同名、与物体集重名都按各自来源分开。
- [隐藏成员](development/2026-12-18-max-hidden-read.md)在一次性的独立副本上读取。导入报告分别统计物体集与组件集。暂不支持的组保留提示。没有改动原生组时，用原件另存的副本重开验证选择、隐藏与组成员。

## 2026-12-18 · 编辑网格复制、独立显示删除和 Maya 成员提示

- [Ctrl+D](development/2026-12-18-duplicate-shortcut.md) 在网格编辑模式下复制整个物体，继续编辑原组件。“编辑网格 → 原位复制组件”保留局部复制，操作后选中新组件。其他模式的键位保持原样。 [独立显示](development/2026-12-18-duplicate-undo-design.md)下的原位副本不再遮住未显示的面，支持跨窗口撤销和重做。
- [独立显示中的删除](development/2026-12-18-delete-impact.md)会在删掉范围外的面或线边之前说明数量，取消不占撤销步。G 不能沿用上一次确认跨界删除。脚本显式执行和原生 Blender 删除命令保持原行为。
- [新建 Maya 文件](development/2026-12-18-excluded-sets.md)会按类别提示完全位于导出范围外的选择集与面书签，不扩大导出对象范围。Max 的[独立写入进程](development/2026-12-18-max-set-guard.md)在修改工作副本前核对请求中的集合类型。

## 2026-12-18 · 快速选择集、大网格编辑和独立显示说明

- 在“显示 → 隔离选择 → 书签”中，右键创建项或书签名称，再选择“在线手册”，可直达 [Maya 2026 对保存书签的说明](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36.htm#GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36__GUID-5C4AFBBE-8393-4A8F-A44D-0988BA112EDD)。保留视窗 F1 原有功能。Ctrl+1 切换独立显示，建立书签才保存该组。
- 改善大网格中点集的创建、增减、回选和细分后读取。独立百万点样本的回选由 8.81 秒缩短到 0.11 秒。操作条件和范围见[实测对照](development/2026-12-18-edit-selection.md)。
- 修复[编辑状态下清理选择集](development/2026-12-18-layer-lifetime.md)可能误删插件同名重建层、完整复制异常回滚时误清空预留名、局部复制中覆盖用户层和最后引用删除后遗留内部属性。修复带断言开发版 BMLayerItem.copy_from 可能直接退出。未更改普通网格复制算法和已有文件布局。
- [验收工具](development/2026-12-18-reuse-checks.md)可从中断批次复核已有结果，保留实际运行来源，默认仍运行明确选定的测试。开发版已通过 78 项独立检查、5 组原生 CTest 和 [5 组真实属性验收](development/2026-12-18-layer-batch.md)。[Tide07](development/2026-12-18-release-matrix.md) 独立骨骼样本 144 帧逐点对照无偏差。测试站保留 572 项和人工记录，补充 MB-21、M3-07、PR-05。

## 2026-12-18 · 旧版安装目录接管与卸载

- 接管已核对的 Selection 便携版时，旧版独有的程序文件按清单和文件摘要逐个处理。遇到来源不明或已改动的旧运行文件先停止并指出路径。保留个人插件、配置、项目及非程序说明文件。
- 增加[已登记安装与便携版升级验收](development/2026-12-18-upgrade-pair.md)，全量核对文件和私有注册项，卸载后检查个人内容。固定旧版载荷的异常路径已验证，跨版本验收单独记录。

## 2026-12-18 · 网格合并、复制与大点集

- Ctrl+J 合并保留点、边、面快速选择集与独立显示面书签。仍存活的外部成员继续可选，整物体槽缺失时保留修复入口。无法安全分辨来源或仍有其他场景依赖时，在修改几何前提示。
- 修复带活动属性的网格分离可能中断、编辑态复制选错属性及原始对象转网格触发断言。保留同名用户属性、UV、材质和顶点组。原有复制快捷键不变。
- 降低多块回并时的临时属性开销，压缩密集点组快照。在可校验的网格上直接核对拓扑与成员，保留通用路径。新增合并、复制分组验收及真实工程回读。[范围和复跑](development/2026-12-18-native-join.md)。

## 2026-12-18 · 面级独立显示、书签和网格分离

- [独立显示](development/2026-12-18-face-bookmark-integration.md)支持在编辑网格的单个实心视窗中限定面范围。Ctrl+1 切换，另存书签后随场景保留。视图名称同时提示范围外选中数，原生全选和反选逻辑保持不变。
- 修正范围外吸附、循环选择、贯穿切割与环切。仅隔开一张面时可以切开其余面，未显示面只跟随共享边界加点。修复编辑撤销时的活动角属性问题。
- [按选择、材质和松散块分离](development/2026-12-18-component-partition.md)时保留组件角色、边界成员、UV 和关联副本的归属。副本不继承原生回写权限。Maya 两种场景格式支持面书签核验及受保护回写，GLB、FBX 保留用户同名属性。
- 新增[可选子项的串行验收命令](development/2026-12-18-isolate-checks.md)，71 个独立检查与 5 个原生测试组通过。测试站沿用 572 个编号，扩充 7 项步骤和预期。已发布的 Selection 包不含这些改动。

## 2026-12-18 · Selection 试用版

- [下载与验收](compatibility/2026-12-18-selection-acceptance.md)对应提交 1842dd792f3。发布安装包、便携包及两份 SHA-256。旧版覆盖升级、卸载登记、用户文件保留、工具连续切换与 LoopTools 编辑历史通过。
- 999,994 点六组复制的分发版单次用时 2.93 秒，临时快照 1,000,850 字节。进程峰值提交内存约 633 MiB，高于开发版的 416 MiB。测试页保留 572 个编号及人工结果，补充 7 项步骤和预期。

## 2026-12-18 · Windows 分发与退出检查

- 窗口清理结束后显式刷新最后一行输出。[空窗口、静默、后台三种退出](development/2026-12-18-release-exit.md)及连续工具切换 23 项检查通过。静默模式保持无结束提示。
- [分发构建](development/2026-12-18-delivery-targets.md)可选择串行链接，减少同时链接多个无关测试程序的内存占用。可选复用同配置构建缓存，验收和安装各用新目录。命令规划与原有分发纯测共 17 项通过。

## 2026-12-18 · 密集选择集复制内存与失败恢复

- 在网格复制期间使用[临时点组位图](development/2026-12-18-compact-snapshot.md)，保留持久目录、普通小组和边面路径。百万点六组的实测快照为原先约 1/35，另验证共享副本、只复制非成员和窗口撤销分支。
- 常规组编辑与复制共用[发布前后检查](development/2026-12-18-set-publication.md)。若写入后报错且未能核实完全恢复，不删除仍可能被引用的图层。跨对象残缺组拒绝回选。

## 2026-12-18 · 分开 Windows 诊断与分发配置

- [Windows 构建脚本](development/2026-12-18-windows-release-profile.md)在应用开发者预设后，显式恢复 Blender 默认 Release 断言设置。用 `--developer-asserts` 仍能生成原生诊断版本。两种构建保留 Python 安全检查、原生测试与跨 CPU 配置。
- 将 Windows 构建和安装清单检查加入 quickcheck。已有历史包不重新标记。

## 2026-12-18 · 大网格复制与菜单响应

- [小选区复制](development/2026-12-18-sparse-duplicate.md)在能验证原有拓扑和标记时只追加新成员。异常时复核目录后再恢复，防止已生效的标记被清除。保留完整重建路径和原生撤销。
- [选择条件](development/2026-12-18-selection-cost.md)改用只读可见计数。增加[密集点组读回](development/2026-12-18-dense-members.md)和[孤立点、无面边及混合输入](development/2026-12-18-duplicate-domains.md)对照，扩充 MB-21 和 PR-04。

## 2026-12-18 · 集合多字段写入时核对结果

- 公共集合管理器逐项回读并复核整批字段。遇到写后抛错或静默未写时，逆序恢复本次写入，保留第三方已经修改的值。恢复不完整时为原始异常附加说明。
- [独立测试与故障注入](development/2026-12-18-set-transaction.md)涵盖不同 RNA 包装、重复写入、恢复再次出错和未设置的默认值。

## 2026-12-18 · 在编辑网格时复制整个物体

- 在“编辑网格”菜单直接加入“复制整个物体”。只复制当前视窗里有可见选区的物体，原组件继续处于编辑状态。原位复制组件、复制并移动、对象模式与用户快捷键均保留。
- [Maya 2026.2 对照与隔离窗口验收](development/2026-12-18-duplicate-command.md)覆盖双视窗、隐藏选择、父子引用、集合成员、形态键、保存重开和中英文鼠标操作。扩充 M3-07，登记三组菜单检查和命令表一致性检查。修正独立显示和视窗命令在开发文档中的缺项。

## 2026-12-18 · 旧工程的独立显示书签

- [恢复读取](development/2026-12-18-legacy-bookmark.md)首尾有空格的 v1 书签。读取和更新成员保留名称原文。新建、改名和导入按去掉首尾空格后的名称检查冲突，保留原有导出校验。
- 后台保存、两次重开与原件散列核对通过。PR-05 加入旧工程兼容步骤。

## 2026-12-18 · 3ds Max 外部引用的贴图路径

- 修复读取 .max 对象引用时把不存在的主工程相对路径传给预览的问题。主目录有匹配文件时保留既有行为。无法确定的外部相对图保留底色并提示，已记录的绝对路径保留。
- [3ds Max 2026.3 对照](development/2026-12-18-xref-texture.md)核对冷开像素和源文件哈希，涵盖同名冲突和主目录缺图。将无宿主纹理测试加入 quickcheck，补充 PR-09。

## 2026-12-18 · 从编辑视窗打开插件的网格菜单

- Maya 布局编辑网格时，视窗的「视图 → 网格上下文菜单」可用鼠标访问 Blender 原生菜单和插件回调。保留组件右键热盒、应用程序菜单键和兼容界面。
- [中英文与分屏实测](development/2026-12-18-plugin-menu.md)覆盖 LoopTools 4.7.7 展平、撤销、插件停用回退与同屏不同区域。扩充 PR-08 的复测步骤。

## 2026-12-18 · 集合侧栏键盘焦点

- [简中关系编辑器](development/2026-12-18-set-focus.md)。筛选文字时 Ctrl+Y 可以重做文本。提交后即使鼠标停在输入框上，W/E/R/Q 仍可切换视窗工具。在页内空白处 Ctrl+Y 可重做场景。
- 私有窗口用同一脚本对比，修复前 2/5，修复后 5/5。兼容布局保持原行为。沿用 RET-17。

## 2026-12-18 · 编辑网格内复制与组件集

- [复制面、点、边和同组成员](development/2026-12-18-edit-duplicate.md)。使用原生操作的实际对应关系，保留逻辑组、来源与已选的关联对象。失败时仍保留几何。独立复制支持一步撤销，复制并移动保留宏的既有撤销边界。
- 初版 35 组全部失效的例子，移动、重开后全部能准确回选。实窗 23 个状态，后续细分、合并与跨网格 57 个检查点通过。1 万点、6 组的中位开销从约 538 毫秒降至 148 毫秒。10 万点仍有停顿。旧工程、未参与的共享用户及版本兼容边界见上文。沿用 M3-07 和 MB-21。

## 2026-12-18 · Assembly 试用包

- [安装、升级与工程验证](compatibility/2026-12-18-assembly-acceptance.md)绑定源码 `264ed6813a1`。覆盖实例与引用保护、对象复制、选择集回写和多切割。安装包及便携包使用同一份含 6,589 个文件的清单。
- 用 Workshop 覆盖升级，再卸载，4 个模拟用户文件保持原样。解压后的 9 项窗口验收、12 个复制按键状态、14 个关联对象编辑状态通过。测试站沿用 572 个编号和原有人工记录。

## 2026-12-18 · 复制后的选择集与回写身份

- [独立复制、关联复制与共享网格撤销](development/2026-12-18-duplicate-identity.md)。解决复制后快速集成员冲突、保存重开变空、原件不能回写且删掉原件后同名副本可接管身份的问题。真实创建副本时解除副本的来源。保留旧版 V1、用户自有属性、原件和已有不明来源副本。
- 按 Maya 2026.2，Ctrl+D 继承对象快速集与隔离书签，Ctrl+Shift+D 的实例不自动加入这两类组。点边面集两种复制都继承。只选一部分时可按可编辑网格回选，整组改动要求完整已选成员。三个物体两个网格的改名、更新、删除和编辑模式撤销重做通过。
- 验证了 12 个按键状态、14 个关联对象编辑状态和 3 种格式的回写与新建导出。保留 Blender 兼容布局的对象继承、原生局部显示、合并记录和 FBX 后备。菜单和第三方手工验收沿用 M3-07、MB-21、BAR-12。

## 2026-12-18 · Max 外部场景只读预览

- [整场景引用与同名零件](development/2026-12-18-max-xref-view.md)。对已加载、可验证、可见的 XRef Scene 显示起始帧。保留父子层级、位置、多边形、可验证的面角 UV 和法线。隐藏或不完整的场景树给出提示，不把外部节点作为普通本地物体回写。
- 同一工程从 3 个物体补到 5 个。改本地名称，Max 重开核对 10 项。另测主文件没有本地物体、三个库重名且一棵隐藏，48 个角逐一核对并重开。外部场景中的相对贴图、动态和嵌套引用仍有限制，沿用 BAR-12、PR-09。

## 2026-12-18 · 原生场景引用保护

- [外部工程校验与复验](development/2026-12-18-reference-protection.md)。对 Maya 文件引用及 Max 的两类 XRef 增加依赖摘要，避免只核主工程。回写前、另存重开后和交付前分别核对。未加载引用不为检测而打开，普通无改动副本保持逐字节一致，明确提示没有复查依赖。未给对象来源标签添加路径或新键。
- 独立 .ma、.mb 和 .max 工程中修改本地物体名。重开 .blend 和原软件副本后，集合、引用关系、编辑和库文件通过核验。Maya 另测原件不变而已加载或延迟加载库发生改变，均阻止回写。相对路径、无法完整核实的嵌套引用需单独处理。此批 Max 的 XRef Scene 仍只保留在原件副本。人工沿用 BAR-12、PR-09。

## 2026-12-18 · 多切割从同一折点接线

- [三价与四价连接](development/2026-12-18-junctions.md)沿用 MB-21。在一条面内折线上继续从下边接入、向上边引出，旧版从第二刀起停止回选，包括未编辑区域。现在核对完整边界、原始拓扑和成员关系后恢复。未改变 Blender 切割、撤销与工程数据格式。
- Maya 2026.2 原生三步和 6 次文件重开作为基准，AxisMeld 窗口的 12 个阶段与 7 组结果符合。只读重开原失败 .blend 也可恢复。后台另核对 8 个正例与 10 个拒绝项。仍不支持任意分支或损坏的证据。

## 2026-12-18 · 共享网格整组回写

- [选中全部实例后回写顶点和 UV](development/2026-12-18-instance-patch.md)。只改一个节点的名称或变换仍可单独提交。改动共享几何但漏选时，启动宿主前提示选全组或新建导出。授权只用于本次提交。Maya 和 Max 分别从原件核对所有者和可编辑状态，只写一次共享几何。
- .ma、.mb、.max 各用一份已有原件和对应的 .blend。单选拒绝、整组修改顶点和 UV、单件改名、原生重开和独立进程回读均通过。独立副本、原命名组、面角法线、材质及层级保留，原件哈希未变。另有 9 项宿主模拟验证保护条件。保留拓扑变更、形状历史、引用与不一致数据的限制。沿用 BAR-12，未代替人工验收。

## 2026-12-18 · 保留原生网格实例

- [网格实例](development/2026-12-18-mesh-instances.md)沿用 BAR-12 和 PR-09。可证明共用数据、面角属性和材质相同的普通实例在新建、导入时保持关联。以 Max 的实际实例关系及 Maya 的共享 shape、完整父路径识别。变换、名称与对象级选择集仍按节点独立处理。不同修改器、参考克隆、无法无损共用的网格继续按原数据展开并提示。共享关系变动时阻止冒充原样复制。
- 三次独立原生往返（.ma、.mb、.max）覆盖两个实例、一个外观相同的独立副本和三个父级。新建后导入、重开 .blend、单独改名回写、再导入均核对网格分区、UV、法线、面材质及仅含其中一个实例和独立副本的选择集。Max 另测引用与 Bend，Maya 另测不同父路径下的同名节点。
- 开发中发现额外来源字段会使旧导出器认不出来源。交付版本复用现有成员摘要。复用三份原生记录重建和重开 .blend，验证新的回写请求与实测请求一致，拆分和误合并均在启动宿主前拒绝。用 Workshop 旧程序重开，再导出带自定义属性的 FBX 及 glTF，6 条内部来源均隔离，保留用户同名属性。重导入材质正确。修正 FBX 对同一网格同一材质同一槽号的误报。
- 本批仅在开发分支。原生共享几何回写仍受保护。宿主分阶段命令及实际限制见设计文档。未将自动结果计入人工验收。

## 2026-12-18 · Workshop 下载

- [Windows 安装包、便携 ZIP 和校验文件](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-workshop-preview)包含 Max 命名选择集、连续多切割与实例法线修复。旧版固定目录升级和卸载试验保留 4 个模拟用户文件。上版入口留存，详见[验收范围](compatibility/2026-12-18-workshop-acceptance.md)。
- 继续使用 MB-21、BAR-12 及 PR-09，未改动原有测试编号和历史人工记录。

## 2026-12-18 · 原生实例与法线

- 修复 Max 读取实例、参考克隆时面板焦点跳到其他物体导致的法线丢失。临时修改器无法清理时停止转换，保留原件。8 个物体的 204 个面角均有法线，独立新建的 7 个自定义法线按角核对通过。
- [原生共享数据](development/2026-12-18-shared-objects.md)导入提示实例展开。补丁回写在重开后验证共享关系，点编辑仍受保护。Max 和两种 Maya 格式均实测改名不会拆散实例。保留 BAR-12、PR-09 及人工历史。

## 2026-12-18 · 直切与折切混用

- [混合切割](development/2026-12-18-mixed-strokes.md)支持同一原面的直切、折切、直切，以及跨缝只在一侧放折点。旧的两份失败文件可直接回选，原有边和新切口分开。新增 7 种不能安全确定归属的对照。MB-21 延续原编号及结果。

## 2026-12-18 · 连续多切割

- 修复连续两次折切同一个原面，或一刀在两面内拐弯穿过原接缝后，快速选择集不能回选的问题。保留原始角点、分段边和相应子面。重开旧故障文件分别恢复 7 与 11 组。无法唯一确定来源时仍拒绝，原有选择不动。
- [窗口与原生往返](development/2026-12-18-consecutive-bends.md)验证 Q 提交、撤销、重做、重开与 .ma、.mb 成员，独立核对改名后的节点身份及构造历史。保留 MB-21 和 BAR-12。

## 2026-12-18 · Max 命名选择集

- 原生 .max 直传和回写副本支持物体级命名选择集。可保留中文名称、成员顺序、同名物体和多次导入批次。回写时校验新旧成员的导出范围，仅改组也会重开核对。保留旧 FBX 和原生无组路径。
- 修复原始标记仍在但来源链接丢失时，误把改名后的原组另建成一组的风险。Max 和 Maya 按原始来源保护。Max 中两个不同节点共享网格仍可分别加入物体组。
- 加快普通可编辑多边形的法线读取。Tide07 的 170 个网格逐个读取和分批读取的数据一致。Max 直传超时能显示最后阶段。初次超时原因未定。[实测与复跑](development/2026-12-18-max-named-sets.md)。沿用 BAR-12 与 PR-09。

## 2026-12-18 · Isolation

- [Windows 安装与便携版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-isolation-preview)对应 [9344405008a](https://github.com/AngelHob/AxisMeld/commit/9344405008abbd7ec5fdbb866112a9e6c38b2be6)。通过 9 项交付窗口检查、上版原位升级、卸载和公开文件回读。测试页保留 572 项与历史结果。
- 修复多切割在面内拐弯后，同一网格 7 个快速选择集都无法回选的问题。单面折线按原始拓扑只读验证，可恢复已存文件。两种 Maya 格式对照、AxisMeld 的 Q 确认、撤销重做和重开通过。复杂多刀仍待扩展。[验证范围](development/2026-12-18-cut-members.md)。
- 在视窗“显示 → 隔离选择 → 书签”和热盒列表中可同时勾选多组。取消最后一组会回到原显示。Ctrl+1 只切换视窗，主动选择“为当前对象建立书签”才随场景保存对象组。
- 两个自动加载开关按面板独立。默认开启新对象，允许跟随选择并清空。支持标准创建、普通和关联复制、直传导入。修复切层后继续跟随及切换新对象开关丢勾。兼容模式与旧版脚本保留。
- Maya 视窗的独立显示书签支持 .ma、.mb 直传、随 .blend 保存、改名和更新成员后回写副本。与同名快速选择集按角色、批次和节点身份分别核对。缺成员、来源不明或标签误换时保留原组并提示。
- 修复 Maya 后台保存会重建面板布局，以及改名可能清除用户同名数值属性或别名连接的问题。带引用、动画、25 fps 非默认播放范围和真实菜单书签的两种格式均完成独立重开。[使用边界和复跑](compatibility/2026-12-18-isolation-acceptance.md)。
- Relations 构建件未公开发布。真实 Maya 菜单已观察，测试退出遇到安全提示，未代替用户确认。保留 BAR-10、BAR-12 的人工验收，专有插件工程仍需单独核验。

## 2026-12-17 · Relations

- 大纲对象行增加所属快速选择集查询。姿态骨骼使用原生选择集，支持热盒、关系编辑器和按行移除。修复姿态模式的默认空格键冲突。
- 相邻两点合并到中心后，根据操作顺序、网格来源与原图核对可继承的成员。修复改绑网格后可能认错端点，以及连续撤销后用户活动属性跳到隐藏层。大网格读取增加只读快速路径。
- .ma 与 .mb 原生直传可载入和回写已验证的对象与组件快速选择集。修复同一物体多个组件域漏读、重复导入、同名物体与组冲突。保留未改的原有组和显式 FBX 备用。
- 独立显示书签按实际视层读取成员，防止旧弹窗覆盖新改名。保护 GLB、FBX 中的内部字段与同名用户属性。详见[使用与验收](compatibility/2026-12-17-relations-acceptance.md)。

## 2026-12-17 · Groups

[Windows x64 试用版和校验文件](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-groups-preview) · [运行时源码](https://github.com/AngelHob/AxisMeld/commit/488cca6c3491a30f711bd330160b7b982364b1db) · [出包与补充回归](compatibility/2026-12-17-groups-acceptance.md#出包与补充回归)

- “窗口 → 关系编辑器 → 集合”提供对象与网格成员查看、筛选、逐行选择和行尾移除。保留齿轮、原生姿态选择集和关闭后的侧栏恢复。修复筛选换行时点击可能落在原成员的问题。
- 快速选择集支持跨对象混合点、边、面，添加与移除当前选择。相同网格与拓扑共享身份层。补充连续挤出、局部合并、溶边、远端删除和限定平面二段倒角的核验。恢复活动属性，保护共享层和同名前缀的用户字段。
- 修复 F8 后立即按空格误触播放、后台脚本无区域环切异常退出。保留 Blender 的原生网格运算、显示模式和非目标快捷键。
- [测试与复跑](compatibility/2026-12-17-groups-acceptance.md)包含 Maya 2026.2 独立对照、四孔板 313 次精确与 11 次保护性拒绝、20 万点性能、旧文件升降级、GLB/FBX、窗口与连续切换。沿用 MB-21、PR-04，人工多屏、数位板、客户工程与商业插件验收保留。

## 2026-12-17 · Sets

[Windows x64 试用版和校验文件](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-sets-preview) · [运行时源码](https://github.com/AngelHob/AxisMeld/commit/3ad9c5e4ebd3c44ec44f10e364c3dc6baaf3dbc6) · [出包与补充回归](compatibility/2026-12-17-sets-acceptance.md#出包与补充回归)

- 增加接缝、展开、材质和连续操作复测。发布包在单一窗口完成 1,200 轮，逐项核对回选、撤销重做与删除清理。保留 MB-21 编号及已有手工结果。

- 集合管理抽为公共模块，复用名称、令牌和事务写入。原有对象集和独立显示数据沿用原格式，姿态模式继续使用原生骨骼集。
- 新增顶点、边、面快速选择集。按原始拓扑证据追踪细分、环切与重排，支持多对象、保存重开、更新、撤销重做和异常记录解除。证据不足保留当前选择。
- 修复复制成员导致多对象集串改，以及启用自定义属性的 GLB 输出内部目录。保留同名用户字段。[操作与验收](compatibility/2026-12-17-sets-acceptance.md)

## 2026-12-17 · Panels

[Windows x64 试用版和校验文件](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-panels-preview) · [运行时源码](https://github.com/AngelHob/AxisMeld/commit/87749191424a31c61e7804a2e98546c947ab9c06) · [出包与补充回归](compatibility/2026-12-17-panels-acceptance.md#出包与补充回归)

- 补充双向骨骼交接、Tide07 副本及 Rigify 与 Pose Library 验收脚本。构建器拒绝已有目录与悬空链接，临时占用时有限重试。重建安装器 SHA-256 与发布版一致。

- 姿态及骨架编辑支持 Q、W、E、R 连续交接和持键左击。保留自定义键、禁用项和插件同键。修复首次左击落在其他编辑器或通道盒时误弹热盒，以及菜单退出后有模态操作未释放的问题。
- 姿态通道盒支持多选、复制粘贴、重置、锁定及关键帧。补充动作槽被约束复用时的保护。曲线编辑器支持按位移、旋转、缩放和轴过滤并框显。
- 大纲右键切换层级、对象内容及选择筛选。创建与选择菜单接通快速选择集，保留原生集合归属。热盒打开实时视图书签、独立显示书签与视口预设列表。
- 时间轴 Shift 拖出选段后可右键创建时间书签、跳转和应用预览。用普通标记名记录长度，移除前缀恢复普通标记。保留锁定和范围恢复入口。详见[验证与已知限制](compatibility/2026-12-17-panels-acceptance.md)。

## 2026-12-17 · Workflow

- “视图 → 视图书签”支持按名称保存、找回和管理透视、正交与相机取景。同层同名相机按实际对象区分，保护间接链接。修复删除书签在编辑模式无法一次撤销的问题。
- 时间轴右键可还原套用选段前或打开工程时的预览范围。左键改键优先，保留高亮。
- 自动设帧或显式设帧时，通道盒菜单保护锁定目标组、采样曲线和 NLA 共用动作槽位，包含微调时暂存的主动作。详见[联合验收](development/2026-12-17-workflow-integration.md)。
- 视窗“显示”增加独立显示书签、上一组切换、命名的对象类型过滤预设。热盒接入新建书签和预设的保存、重置、删除。保存和删除沿用面板确认。
- 通道盒支持 Ctrl 增减、Shift 连选、右键批量重置、锁定、复制粘贴和设帧。修复撤销导致选区身份丢失、XYZ 全锁时误写四元数 W，以及批量操作中设帧失败提示遗漏。保留直接录入批改与 Alt 单独录入。
- 时间轴刻度尺支持 Shift 拖选、Alt＋Shift 保持播放头和右键设置范围。增加播放、起点及逐帧和关键帧导航。快捷键审计逐项核对原生顺序和新增绑定。
- 抬头显示增加播放范围及目标帧率、焦距、场景时间码、比例编辑、网格对称轴和视窗渲染器。只读取 Blender 数据，按视窗切换。
- [验证与边界](compatibility/2026-12-17-workflow-acceptance.md)列出独立测试、窗口回放与待人工验证项目。

## 2026-12-17 · Direct 原生场景与视窗

- [原生场景](development/2026-12-17-direct-scenes.md)默认使用本机授权的独立 3ds Max 或 Maya 读写 .max、.ma、.mb。保留 FBX 选项。原生导入后支持整批或仅选中回写到新副本，已有目标、身份冲突、原件变动和不支持的结构编辑会被拒绝。
- [视窗读数](development/2026-12-17-viewport-feedback.md)移到窗口底部。变换期间保留视图菜单与工具设置，底栏收起时读数显示在视窗下沿。
- [单列工具箱](development/2026-12-17-single-toolbox.md)覆盖旧工程、多视图和布局恢复。保留原生工具栏的手动开关。
- [抬头显示](development/2026-12-17-hud.md)接入十个原生开关。顶部和空格热盒复用勾选状态，区分当前视图、相机数据和全局偏好。更新 MT-23、RET-15、RET-18、PR-09、BAR-12，沿用全部 572 个编号及原有验收状态。

## 2026-12-17 · 3ds Max 双向交换

- Windows 对象模式下，“文件 → 导入”及“文件 → 导出全部”增加 [3ds Max 场景 (.max)](development/2026-12-17-max-exchange.md)，支持仅选中对象。每次使用本机授权的独立 Max 进程，导入要确认可信，导出先重开暂存场景，拒绝覆盖已有文件。
- 修正 Max 原生缓入缓出动画导入后在关键帧之间变为直线的问题。按原场景帧率逐帧采样。独立英寸制动画中 26 帧的父子层级、相机和灯光共 104 个位置，最大误差约 0.103 毫米。
- 修正 24 fps 动画在 Max 中帧号漂移及静态选择多出动画的问题，合并时保护现有时间线。保留 Maya、FBX 与原生文件菜单。Max 经 FBX 中转，修改器、插件和材质节点可能丢失，分数帧率会提示检查。
- 3ds Max 2026.3 实测独立动画小样、Max 原生长方体和 Tide07 第 94 帧的 170 个静态网格。沿用 BAR-12、PR-09 及原先的验收状态。
- [Windows 试用发布](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-max2-preview)的 ZIP 解包后 9 组交互回归及安装器的升级、占用保护、卸载验证通过。安装版复跑 .max、.ma、.mb 和中英文入口。

## 2026-12-17 · Studio 生产试用

- 原 Arnold 位置显示[当前渲染器](development/2026-12-17-render-engine-menu.md)。五套菜单和 F6 共用 Blender 原生列表。渲染、结果、设置之后依次提供场景导出、灯光、着色器、体积和实用工具。
- [帮助](development/2026-12-17-help-feedback.md)移除六个 Maya 占位项。搜索支持[操作器 API](development/2026-12-17-operator-api-search.md)与中英文名称，反馈打开公开 GitHub Issue 编辑窗口，图片和正文由用户自行粘贴提交。
- 修复[后台创建灯光](development/2026-12-17-background-undo-hud.md)等可撤销操作请求显示浮动面板时的崩溃。

- [多切割](development/2026-12-17-knife-edge-snap.md)在第一刀前预览边和落点。从轮廓外或面内靠近边时使用同一套定位，保留中点、忽略吸附、自由切割和原生键位。按 Q 等工具键提交已放置的切口。
- [热盒](development/2026-12-17-hotbox-footprint.md)收紧空格外围行和标记环。长列表可借用同一窗口内的时间线区域。[划过子列表](development/2026-12-17-hotbox-list-return.md)后仍能直接划向同环按钮，如 UV 转物体模式、法线转多切割。[工具架分隔符](development/2026-12-17-shelf-separator.md)右键可单独移除。
- [动画与渲染](development/2026-12-16-animation-render-menus.md)增加分量关键帧、播放、渲染设置等入口，显示场景实际测试分辨率。[剪辑](development/2026-12-16-sequencer-workspace.md)新窗默认上方预览、下方时间线，个人工作区保留视图和预览高度。
- [Maya 交换](development/2026-12-17-maya-exchange-timing-and-images.md)修正分数帧率的关键帧漂移及特殊路径中转时的相对贴图丢失。[插件验证](development/2026-12-16-tide07-plugins.md)补充 LoopTools 与 Extra Mesh Objects。
- [安装器](development/2026-12-17-windows-upgrade.md)改为固定目录升级，登记当前用户卸载入口，保护个人设置、插件和本地改动。ZIP 仍可独立解压。公开验收目录沿用 572 个编号和已有状态。

## 2026-12-16 · Tide 07 制作流程

从首选项的兼容界面返回时，每个主窗恢复自己原来的工作区。处理多个窗口同时请求同一工作区、快速回切、关闭窗口和重新打开工程。保留已选菜单集、工具架和从属浮窗。

修复 GLB 导出完成后退出、插件延迟释放弱引用和读取实例对象时的崩溃，补齐提前中止实例遍历的回收。FBX 嵌入图片按关联库解析，导入支持 Maya 的 Short 整数属性。Maya 导回中转文件保留贴图相对位置，BVH 读取后及时关闭文件。

[制作设计与复测](development/2026-12-16-tide07-production.md)涵盖建模库、绑定、动画、几何节点、镜头、合成、剪辑和跨软件交付。RET-12 和 PR-08 补充手工步骤，保留原编号与状态。全流程样例覆盖范围内用于试生产。其他扩展、设备和真实团队项目须单独核对。

## 2026-12-16 · 同组页签拖回侧栏

修复分类页和 3D 视图合在同一组时，松手未能放回侧栏的问题。请先点同组的 **3D 视图**，再把相邻的分类页签拖到右侧栏，看到预览后松开。按 Esc 可取消。

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-redock-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/2fbf6ec9b1e864d97ce8e19d8532704833a8891f) · [设计](development/2026-12-16-redock.md) · [验证记录](compatibility/2026-12-16-redock-acceptance.md)

## 2026-12-16 · Windows 安装器、崩溃报告与 Maya 工具交互

[Windows 预览与校验文件](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-crash-preview) · [源码 0f6f3daeeaa9](https://github.com/AngelHob/AxisMeld/commit/0f6f3daeeaa97ae9e1a2f46a954d9d8508239a70) · [测试范围与版本摘要](compatibility/2026-12-16-crash-acceptance.md)

- [安装器](development/2026-12-16-installer.md)可单文件安装到新目录，保留 ZIP 和原有版本。本批未做数字签名。
- [崩溃报告](development/2026-12-16-crash.md)默认保存在本机。只有在首选项中主动授权且允许联网后，程序才会通过用户的 GitHub 账号自动公开提交版本、故障类型与可识别的命令顺序。
- [视图框选](development/2026-12-16-tool-select.md)修复常规启动后激活变换工具，从空白左拖误移动对象的问题。Shift 切换、Ctrl 减选、Ctrl＋Shift 加选。保持工具手柄、Q 轮换和用户选择的拖动方式，设置、下拉菜单与饼菜单显示实际动作。
- [拖回侧栏](development/2026-12-16-redock.md)支持把单个分类拖回原侧栏或隐藏后的原边缘。保留已有视图、页签和分类宽度。
- [工作区菜单](development/2026-12-16-workspace-popup.md)将工程工作区名称输入框移入重命名对话框，保留已有工作区。顶部菜单集只列出五个专业，勾选当前实际使用的一项。

## 2026-12-16 · 同步渲染后的窗口恢复

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-render-preview) · [四版本对照与验收](compatibility/2026-12-16-render-acceptance.md) · [源码 75eb178131d6](https://github.com/AngelHob/AxisMeld/commit/75eb178131d6c040aa048f6e5a7a12ec629700d1)

同一测试在官方 Blender 5.3.0 上 6 组通过，在保留相同断言的上游 5.4 Alpha 和 Layers 各复现 4 组同步退出。修复版本机构建和 ZIP 解压版各通过 6 组，窗口回放 28 组均有通过记录。匿名下载后 9 组交互通过。

- [渲染上下文](development/2026-12-16-render-context.md)按 Blender 原生成对释放的顺序恢复窗口。保留同步和异步调用语义、后台渲染、顶部按钮及现有断言。
- 新增 [RET-21 窗口回归](../tests/python/axismeld_render_context.py)，分别检查 Vulkan 与 OpenGL 下的启动脚本、连续同步调用、写盘、F12、取消、异步作业与视窗重绘。保留此前 567 条记录及已有人工状态。

## 2026-12-16 · 层编辑器的成员选择和集合归属

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-layers-preview) · [验收与校验值](compatibility/2026-12-16-layers-acceptance.md) · [源码 3e40d2bfcd16](https://github.com/AngelHob/AxisMeld/commit/3e40d2bfcd16f01c11acb76bf2ad471ca7b52125)

正式构建完成 28 组窗口回归、5 组工作区、10 项 CTest 和两套层编辑器检查。后台渲染对照为 0 → 960 → 0 个可见像素。打包与匿名回读各完成 9 组交互，9 类旧入口未缺项。使用界面内同步 Cycles 脚本前请先看[已知问题](CURRENT_ISSUES.md)。

- 在通道盒下方的层编辑器中，[单击状态图标](development/2026-12-16-layer-members.md)选择可见且能选择的成员，含子集合。Shift 单击追加，空集合保留已选项。名称独显、眼睛、局部集合与原生视图层控件保留。
- 眼睛左侧的[集合菜单](development/2026-12-16-layer-edit.md)直接添加和移除选中对象。沿用 Blender 多集合，移除只解除直接归属，必要时先链接回对应场景根。菜单说明渲染风险，底部报告实际改动数量。共享该集合的场景也会生效。
- 开发副本通过成员选择及 47 项归属检查，含共享场景、空集合、撤销重做、隐藏路径、链接库、集合实例循环和保存重开。保留此前 565 条验收记录，RET-19、RET-20 待人工复核。

## 2026-12-16 · 侧栏焦点与底部命令搜索

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-focus-preview) · [验收与校验值](compatibility/2026-12-16-focus-acceptance.md) · [源码 64f244625140](https://github.com/AngelHob/AxisMeld/commit/64f244625140654961b6e723c3f6aa757fa8201a)

合并版通过 28 组窗口回放、5 组工作区专项、4 项原生检查、公开回读、自动保存恢复与 Maya 样件往返。原有 9 类入口清单未缺项。

- [侧栏焦点](development/2026-12-16-sidebar-focus.md)按当前视图实际启用的快捷键切换工具、切换通道盒和属性页、重做。输入框内 Ctrl+Y 只重做文字，Ctrl+Shift+Z 保留。用户重绑、禁用、插件页、原生侧栏和模态操作优先。中文名称按 Maya 统一为“建模工具包”。
- [底部搜索](development/2026-12-16-status-search.md)从同一窗口的 3D 视图查找命令。解决了网格细分在编辑模式下显示为不可用和框显选择缺少当前视图的问题。保留无 3D 视图的原生回退、Python 控制台、信息窗口和工作区名称输入。
- 开发期通过 28 组焦点回放和 8 组骨架、姿态、曲线、晶格对照。实际按键覆盖重绑与禁用，命令搜索覆盖视图框显和网格细分。RET-17 与 RET-18 待人工验证，保留此前 563 条验收记录和已有人工状态。

## 2026-12-16 · 通道盒、工具箱和时间轴

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-channels-preview) · [验收与校验值](compatibility/2026-12-16-channels-acceptance.md) · [源码 a489c05cf961](https://github.com/AngelHob/AxisMeld/commit/a489c05cf961249191f74fd3a8288b0cfc5c9d88)

9 类入口清单没有缺项。通过 28 组窗口回放、5 组工作区专项、4 项原生测试、解压和公开下载回归。补验独立进程自动保存恢复、百万面样例、链接库混用负例和 Maya 往返。鼠标停在侧栏时的视图快捷键另由 M4 跟进。

- [对象通道盒](development/2026-12-16-channel-input.md)直接输入对所有可写选中对象设置相同数值，Alt＋单击只改活动对象。按轴检查锁、旋转表示和驱动，保留仅在确认时按 Alt 的增量输入、原有拖动与原生属性。修复框内撤销后误改其他对象，以及带驱动的动画通道多写隐藏关键帧的问题。
- [左侧工具箱](development/2026-12-16-toolbox.md)的六个基础工具和最近工具支持双击显示工具设置，保留返回页签。最近工具只能重新激活当前模式可用的工具，不重复执行上次编辑。
- [时间轴](development/2026-12-16-frame-step.md)前后逐帧各走一帧。原先按秒或按帧数跳转的两个按钮移到播放选项内，保留场景配置、原生时间轴和序列编辑器行为。
- 开发期通过通道盒 38 项输入回放、25 次单步撤销和 3 次重做，左侧工具箱六项双击与最近工具切换，以及三种窗口宽度的逐帧和步长点击。47 组 507 项 Python 和 8 项独立检查通过。RET-14～16 仍待人工验证，保留上版全部 560 条验收记录及原有人工状态。

## 2026-12-16 · 个人工作区、专业预设和属性编辑器

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-workspaces-preview) · [验收与校验值](compatibility/2026-12-16-workspaces-acceptance.md) · [源码 29c2b04857ef](https://github.com/AngelHob/AxisMeld/commit/29c2b04857ef653143a3458b532afd9c4b821dc0)

发布前通过 4 项原生测试、28 组交互回放和 5 组工作区专项回归。打包与公开下载副本各通过启动检查及 9 组交互回归，ZIP 摘要一致。公开验收页 6 项资源逐字节核对通过。

- 顶部“工作区”支持另存、更新、改名、删除、重置和恢复上次布局。个人命名副本与最近布局分开，退出和切换工程时不改命名副本，保存失败保留原文件。[工作区](development/2026-12-16-workspaces.md)只带界面，旧工程工作区和偏好设置里的原生兼容模式保留。
- [浮窗和页签](development/2026-12-16-workspace-windows.md)保存分区、同类多页、页签顺序、侧栏与折叠状态、四视图及浮窗位置。当前工程复用对应编辑器，跨工程按编辑器类型重建，避免带入旧工程的图片、脚本和对象。
- [常规和六个专业预设](development/2026-12-16-workspace-presets.md)复用同一套工作区机制。[属性编辑器](development/2026-12-16-property-tabs.md)按对象、形状、数据、材质与骨骼组织页面。修复宽度变化后第一帧绘制与点击错位，保留原生属性窗口、通道盒与层。
- 开发期通过 47 组 507 项 Python 检查、8 项独立检查、真实窗口的普通启动、跨工程与异常打开、双屏位置、三次固定图片回切、页签拖序、属性页和 24 种编辑器检查。RET-09～13 待人工验证，尤其是实体拔屏、混合 DPI、个人插件和日常工程。保留原有 555 项和 47 条人工记录。

## 2026-12-16 · 视口显示、停靠与工具架

- [显示与热盒](development/2026-12-16-view-continuity.md)共用当前视图的隔离成员和视口过滤操作。移除最后一项继续保持隔离和选择。原生局部视图命令及所有既有命令 ID 保留。
- [停靠组](development/2026-12-16-dock-continuity.md)优先沿独立边收拢，修复删除区域后恢复尺寸混淆、最后一组无法使用和窗口缩放后漏出工具的问题。
- [工具架编辑器](development/2026-12-16-shelf-continuity.md)支持移动整页、相邻新建和删除后选择邻页。修复窄窗多行编辑按钮逐行右移。
- 增加 RET-06～08。[验收记录](compatibility/2026-12-16-continuity-acceptance.md)包含旧版复现、4 组 CTest、28 组窗口回放、公开包回读及可用键对照。实体撤屏、真实工程和第三方界面扩展仍待人工核对。

## 2026-12-16 · 视图栏变换控件

- 按用户提供的参考图，[变换控件](development/2026-12-16-viewport-transform.md)在 Maya 布局中直接复用 Blender 的变换方向、轴心、吸附和衰减编辑整组控件。保留“全局”等方向名称、吸附目标或混合文字、原生宽度、下拉菜单和当前模式的禁用状态。精简栏的其余按钮与个人工具架保持原样。
- [变换控件回归](../tests/python/axismeld_viewport_transform_events.py)在 1920 × 1000 和 1024 × 768 下对照对象与编辑模式，检查中文名称、开关间距、弹窗和窄窗滚动。两种布局开关中心距相同，悬停底色每侧相差 1 像素。另在 1280 × 720 检查了简中“全局”、点边面 Ctrl、Shift、独立显示、标题栏扩展回调和浮窗返回。
- [Windows x64 验收](compatibility/2026-12-16-viewport-acceptance.md)记录 28 组窗口回放、首次启动重启、解压与公开下载。新增 RET-05，实际高 DPI 与第三方自绘扩展仍待人工复核。

## 2026-12-16 · 默认打开 AxisMeld

- 公开包只提供 `AxisMeld.exe`。正常启动、新建和打开旧工程默认进入 Maya 工作区与键位，原生界面收到左上角菜单 → 偏好设置 → 界面 → 显示。点“Blender 兼容界面”立即切换，保存偏好后跨重启生效。完整命令、编辑器和原工作区保留。详见[启动设计](development/2026-12-16-maya-startup.md)。
- [页签历史](development/2026-12-16-dock-history.md)跟随所属页签切换、复制、移动和关闭。UV、图像及 3D 不再串用其他页签的历史。普通浮窗可以返回原视角，[视图栏](development/2026-12-16-viewport-retention.md)按视图恢复，沿用原生扩展回调与选择模式。
- [个人工具架](development/2026-12-16-shelf-retention.md)按页保留最近一次删除。配置损坏时继续显示最近的有效布局，阻止覆盖原件和备份。
- 开发构建通过首次启动六个进程、偏好按钮鼠标回放、旧工程与偏好文件校验、8 组页签历史、23 种浮窗编辑器返回和原有停靠回放。45 组 Python 共 486 项，四组原生 CTest 通过。RET-01～04 待人工核对，旧版已混排的历史只能按保存顺序归属。实体多屏、第三方插件和实际生产工程仍需验证。

## 2026-12-15 · 开发者接手和多人分工

- [贡献者指南](../CONTRIBUTING.md)给出开发分支、完整克隆与轻量阅读两条路径、源码和测试对照表、验收示例、提交目标。仓库首页指向开发分支，保持默认分支与开发分支分离。
- [路线图](ROADMAP.md)记录常规工作区、Docking、Controls 三个阶段，将剩余工作拆分为可并行验证的任务。同步[接续说明](HANDOFF.md)、[已知问题](CURRENT_ISSUES.md)、[构建入口](BUILD_AND_DELIVERY.md)和[使用指南](development/2026-12-15-windows-pilot.md)。补充 Maya 交换限制，3ds Max 继续搁置。
- 新增 `python -B tools/axismeld/quickcheck.py`。独立检查覆盖 31 项 Python 测试、输入快照和验收目录，缺文件时返回非零。另用未登录连接从 GitHub 拉取独立轻量检出，验证这些检查所需文件。完整源码目录以已安装依赖执行 [Windows 配置检查](development/2026-12-15-reproducible-windows.md)，通过 LFS 校验和 CMake 工程生成。
- 仅更新开发工具和文档。Controls 程序、发布标签、人工编号、结果及测试页未改变。另一台电脑完整编译、实体输入和真实工程验证仍待完成。

## 2026-12-15 · Maya 视图栏、工具架与场景交换

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-controls-preview) · [功能入口、校验值与验收记录](compatibility/2026-12-15-controls-acceptance.md)。重新下载后核对 ZIP 与校验文件，9 组交互复测通过。公开验收页保留旧记录并新增 12 项。

- [视图栏](development/2026-12-15-viewport-strip.md)按参考图改为上排六个菜单、下排分组图标。面板菜单保留 Blender 模式菜单和原生视图栏，网格选择和绘制遮罩复用原生控件。Ctrl+1、虚线方框与显示菜单共用独立显示。编辑网格时隔离正在编辑的对象，暂不隔离单个面。原扩展到顶点操作可 Ctrl 点击顶点图标。
- [工具架](development/2026-12-15-bar-controls.md)调整底板、图标大小、分隔线和下拉框。右键支持就地移除和插入分隔线，齿轮可恢复或再添加。保留个人配置，状态行支持单项隐藏和恢复。[专业模块](development/2026-12-15-team-modules.md)拆分建模、UV、绑定、动画、特效和渲染的界面配置。
- [场景交换](development/2026-12-15-scene-bridge.md)通过本机授权 Maya 读写 .ma 与 .mb。FBX 中转有兼容边界。3ds Max 搁置。
- 对比 Docking 版的 644 个命令 ID、25 个菜单动作、46 个工具与创建入口、24 个编辑器和视图入口，均保留。28 组窗口回放、视图栏与常规及窄窗工具架测试、4 组 CTest、31 项安装件 RNA 测试通过。实测两种 Maya 文件导出与导入、原文件保护和错误路径。BAR-01～BAR-12 待人工验收，保留所有历史记录。

## 2026-12-15 · 紧凑顶栏、选项卡停靠和播放范围

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-docking-preview) · [源码、校验值与验收记录](compatibility/2026-12-15-docking-acceptance.md)。28 组原生界面验证通过。独立下载件完成 9 组工具回归和停靠、顶栏、范围 3 组额外复测。

- [顶栏层级](development/2026-12-15-docking-bars.md)和[实测](compatibility/2026-12-15-docking-bars.md)。工作区和锁内嵌主菜单。状态行分组独立折叠，固定右侧按钮。工具架左列切页与管理，选项卡和图标同组，支持隐藏选项卡、状态行和整架。3D 单视图的双点并入本地菜单，100% 实测画布上缘从 195 到 162 像素。
- [面板停靠](development/2026-12-15-docking.md)和[双屏](development/2026-12-15-docking-monitors.md)。原生编辑器单页或整组拖动，四边分割、蓝三角与页签合并、拆出和跨窗回并、方向与收拢。通道盒、属性编辑器、建模工具集和工具设置支持独立分类拖出。保护正在编辑的区域、锁定布局、原生历史、同类视角和取消前状态。
- [播放范围](development/2026-12-15-maya-range.md)支持拖动左右端与整体，沿用原生数字和撤销。修复高缩放下底部帧尺只剩数像素的问题。1024×700 下 150% 和 200% 的帧尺实测分别为 33、44 像素。
- 已回归两种窗口宽度的工具架编辑、重启和损坏配置。原生 GUI 事件覆盖同类 35/77 mm 视角、面板保存重开、编辑交接、拖动取消、窄窗与锁定，另验证自动保存恢复和前版回读。双屏覆盖真实窗口定位和模拟显示器失联。实体鼠标、显示器物理拔插、混合 DPI 与工作室插件组合仍需人工复核。
- 公开测试新增 DOCK-01～20，共 535 项，当前 518 项；47 条人工记录原样保留，当前待测 473 项。自动化结果未用于替用户勾选。

## 2026-12-15 · Maya 常规工作区与个人工具架

- [工作区与工具架操作](development/2026-12-15-maya-general.md) · [界面分析和路线](development/2026-12-15-maya-ui-roadmap.md)。Maya 键位启用后从顶栏 Maya 进入独立常规工作区。保留 Blender 的原始工作区、模式菜单、原生工具、侧栏和插件入口。
- 四行顶栏将主菜单、状态行、工具架页签与按钮分开。状态行六组可独立收纳，F2～F6 平铺菜单。中键拖工具或受支持的菜单项，Ctrl+Shift 单击菜单追加，支持架内重排、移除、创建个人页、重新加载及上版备份。工具架只保存已登记的动作名。
- “窗口”打开 24 个原生入口。“面板”在当前视图区切换并可返回。右上角锁保护区域结构。属性页与通道盒独立记宽，修复非活动视图侧栏历史保存；底部场景和预览范围分开拖动。多切割等编辑可交接给左侧工具箱和顶部工具架。
- 修复默认 FBX 读取时在校验前缺失的面角边索引，复测 [Maya 双向静态 FBX](compatibility/2026-12-15-maya-exchange.md)、[真实工程与扩展](compatibility/2026-12-15-project-roundtrip.md)。隔离书签校正为场景共享、各视图独立启用，未适配的动作保留灰项。
- Windows 候选程序通过 43 组 467 项 Python、4 组原生测试、31 项输入回读、24 组主界面、导航、视图锁、操纵器、布局锁、时间轴、三进程工具架、六进程定时恢复及 22 种模式审计。新增 PR-01～11，保留既有人工结果。[公开版验收](compatibility/2026-12-15-production-acceptance.md)已核对 ZIP、独立校验文件、两份解压包与站点字节。
- 待实测项目有实体手写笔和键盘、另一台电脑、团队插件及工程。模拟窗口可能抢前台。Windows 端基于 Blender 5.4 Alpha，未承诺任意页签停靠、双手柄范围滑块、自动移植 MEL 或完整动画交换。

## 2026-12-15 · 工具栏、热盒和菜单切换

- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-unified-tools-preview) · [验收记录](compatibility/2026-12-15-unified-tools-acceptance.md) · [源码与校验值](compatibility/2026-12-15-unified-tools-preview-snapshot.json)。安装版 22 组窗口事件通过，解压和匿名回读各 9 组，安装版和回读版均完成定时恢复。
- [使用说明](development/2026-12-15-windows-pilot.md) · [交互规则](development/2026-12-15-unified-tools.md)。在同一 3D 视窗中，工具栏松开、标题栏选中命令、热盒选定工具与键盘切换共用原编辑的确认与撤销。空菜单、移出取消和灰项保留待确认预览。多切割已落段时右键提交，Esc 取消，仍使用 Blender 的几何实现。
- [界面和简中](development/2026-12-15-unified-ui.md)。补 F4 物体与姿态动画、运动路径的原生入口。校对菜单集、子菜单和编辑器提示。保留 Blender 编辑器、工作区布局、原生菜单和页签。
- [输入](development/2026-12-15-unified-input.md)。按实际合并的键图检查插件冲突、用户重绑与禁用，覆盖雕刻和绘制。重命名、失焦和跨窗松开保持原有操作边界。
- 已对照 Maya 2026.2 实测工具栏、菜单、右键和取消。通过连续切割与挤出的分步撤销、重做，449 项 Python、152 项原生检查和 31 项后台 RNA。新增 UT-01～15 均留作人工验收，原有标记不变。

## 2026-12-15 · 松开手柄后切换工具

- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-drag-keys-preview) · [验收记录](compatibility/2026-12-15-drag-keys-acceptance.md) · [源码与校验值](compatibility/2026-12-15-drag-keys-preview-snapshot.json)。新版通过 440 项 Python、152 项原生、31 项后台 RNA 及 17 组窗口检查。公开回读复测 5 组窗口事件和定时恢复。
- [待开发清单](development/2026-12-15-pending-work.md)按后续优先级与状态分类，区分灰色命令和独立选项。
- [使用说明](development/2026-12-15-windows-pilot.md) · [两端对照](development/2026-12-15-drag-keys.md)。拖动操纵器时点按或长按工具键，继续原来的变换。左键和中键都在松手时确认，不补切。松手后重新按键可切换或打开工具菜单。
- 保留菜单或键盘启动的待确认编辑直接按工具键提交。区分从菜单释放鼠标和真正拖动。多切割单点和撤回全部切线后的手动回车不再新增空撤销。
- Maya 2026.2 和本版 72 组拖动时序对照通过。从真实标题栏启动移动、旋转和缩放，按 Q 保留变换，单步撤销恢复。新增 DK-01～06 待人工测试。

## 2026-12-15 · 先确认，再切换工具

- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-handoff-preview) · [验收记录](compatibility/2026-12-15-tool-handoff-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-handoff-preview-snapshot.json) · [Maya 对照](compatibility/2026-12-15-maya-tool-comparison.md)。重新编译后通过 440 项 Python、152 项原生、31 项后台 RNA 及 17 组窗口检查。公开回读复测 5 组交互及定时恢复。手柄松开后两边切换一致，拖动中的点按及单点切割存在差异。
- [使用说明](development/2026-12-15-windows-pilot.md) · [交互设计](development/2026-12-15-tool-handoff.md)。Maya 预设下，按新工具快捷键，先按旧操作的 Enter 语义确认，再执行新快捷键。移动中切到倒角，Esc 只取消倒角，Ctrl＋Z 再撤销移动。
- 窗口管理器统一识别真实绑定和当前工具注册表，移除视窗的目标命令清单和变换类型清单。支持按名称或序号激活工具、AxisMeld 工具命令及直接启动原生交互编辑。保留框选的加减方向、空预览退出、表达式与专用输入。
- 23 组工具交接、13 组手势对照、9 组多切割和 28 组既有切换通过。包括运行时新注册工具、曲线编辑、指向法线、圈选、没有模态键图的体素大小编辑和独立撤销。TH-01～08 留给人工验证。

## 2026-12-15 · 切换工具时确认编辑与 Maya 中文术语

- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-switch-preview) · [验收记录](compatibility/2026-12-15-tool-switch-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-switch-preview-snapshot.json)。440 项 Python、152 项原生、31 项后台 RNA 和 15 组窗口检查通过。已匿名下载并复测三组工具操作和跨版本定时恢复。验收提交补充拖动中切换及折痕等 10 组用例，两份解压版均通过扩展后的 28 组切换。
- [操作速查](development/2026-12-15-windows-pilot.md) · [工具切换规则](development/2026-12-15-tool-switch.md) · [中文对照](development/2026-12-15-maya-terms.md)。AxisMeld Maya 2026 在 3D 视窗按当前工具快捷键切换。已落下的多切割线段、倒角、内插、对象和网格变换、挤出移动、环切滑移及边和顶点滑移沿用原生确认与撤销。未落段或仅悬停选环时退出空操作。
- 兼顾按住工具键的标记菜单、改绑和停用、Esc、表达式输入与相对角度参照边。未接入鼠标点击工具栏的跨工具确认。公开包保留默认 Blender 预设和全部原生菜单。
- 依据 Maya 2026.2 核对 101 个专属中文词条。真实窗口模拟输入验证 9 组多切割、28 组工具切换（含扩展用例），双语两档缩放共 56 项。新增 TK-01～12，待用个人键位、鼠标或数位板在项目副本复测。

## 2026-12-15 · 视窗最大化、专注模式与生产试用

- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-panel-display-preview) · [验收记录](compatibility/2026-12-15-panel-display-acceptance.md) · [源码与校验值](compatibility/2026-12-15-panel-display-preview-snapshot.json)。437 项 Python、152 项原生、31 项后台 RNA 和 17 组热盒与视窗检查通过。公开包复测定时恢复和三组窗口操作。默认 FBX 静态导入存在索引报错，Legacy 备用入口三次回读干净。
- [试用指南与速查](development/2026-12-15-windows-pilot.md) · [交互设计](development/2026-12-15-panel-display.md)。Maya 键位下，Shift＋空格最大化当前 3D 视窗，Ctrl＋空格进入专注，原键还原。两种状态互斥。保留资产架和原生退出入口。输入文字时保留空格。
- 修复同帧轻按普通空格误启动播放，以及专注保存后重开时顶部工具标题栏意外显示。重编 Windows 原生程序。公开包默认 Blender 键位不变。
- 验证旧版偏好和场景、网格及 UV 修改、撤销重做、备份和对象模式定时恢复。对 22 种视窗模式做原生菜单静态对照。新增 PD-01～09，保留已有人工结果。
- [键位审计](compatibility/current-input-audit.md)现有 66 条带默认键的命令、68 项输入，185 张受保护键图通过检查。仍须用项目副本核对个人设备、扩展和实际交付流程。

## 2026-12-15 · Ctrl＋A 切换属性和通道

- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-attribute-channel-preview) · [验收记录](compatibility/2026-12-15-attribute-channel-acceptance.md) · [源码与校验值](compatibility/2026-12-15-attribute-channel-preview-snapshot.json)。431 项 Python、28 项 Blender 后台 RNA 和 8 组窗口回归通过。公开下载副本通过三组复测。
- [属性和通道](development/2026-12-15-attribute-channel.md)沿用已有的 Properties 和条目侧栏。AxisMeld Maya 2026 预设下，对象、编辑网格、编辑骨架和姿态模式的 3D 视窗用 Ctrl＋A 来回切换，Ctrl＋Shift＋A 全选。权重绘制借用姿态键图时仍走原生行为。
- 使用 Window → Maya Menu Sets → Modeling → Windows → General Editors 下的 Attribute Editor 和 Channel Box / Layer Editor 可分别打开属性和通道。五组菜单集都能找到。当前接入原生对象、骨骼属性和变换通道，未添加 Maya 层管理。Space 热盒中的同名项仍保持原状。
- 恢复切换前的属性页和搜索条件，尊重手动调整、被固定的编辑器与其他窗口。没有兼容的属性编辑器时显示条目侧栏并提示。无有效目标时不补选。保留 W/E/R 工具面板返回、F2～F6 平铺菜单和全部原生入口。
- 对照已发布程序中的简中“条目”页签，开发分支校正三处提示。已通过 6 项翻译测试和独立本机副本的属性通道窗口回归。原发布包及其校验值保持不变。
- [键位审计](compatibility/current-input-audit.md)现有 64 条带默认键的命令、66 项输入。新增 AC-01～08，明确 PN-06 的 Space 热盒范围，保留所有人工标记。

## 2026-12-15 · F2～F6 菜单集

- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-menu-sets-preview) · [验收记录](compatibility/2026-12-15-menu-sets-acceptance.md) · [源码与校验值](compatibility/2026-12-15-menu-sets-preview-snapshot.json)。按用户决定保留所有平铺菜单。标题栏空隙用 Alt＋中键左拖可显示右侧控件，右拖返回。公开下载版已复测。
- [菜单集键位与操作](development/2026-12-15-menu-sets.md)按 Maya 2026.2 分别切换建模、绑定、动画、特效和渲染。仅在 AxisMeld Maya 2026 的 3D 视窗生效。按键切换不更换工作区或视角。右视、顶视、相机和反向观察保留原生菜单入口。
- “视图 → 视窗菜单”可指定菜单集。选 Maya 恢复跟随当前工作区，选 Blender 走原生菜单。保留原来的全局栏、模式菜单和插件入口。较长的特效菜单可能需要横向滚动标题栏才能看到右端着色按钮。
- [输入审计](compatibility/current-input-audit.md)共 63 个默认命令、65 次输入、187 张受保护键图。40 组 426 项 Python 检查、25 项 Blender 后台验证及 8 组窗口回归通过。未改变前版原生程序或新增算法。新增 MS-01～07，明确 VM-01 的跟随条件，原人工状态保留。

## 2026-12-15 · 视窗菜单切换、侧栏折叠与工具环中心

- 在有 Maya 分组的建模和绑定视窗中，[视图 → 视窗菜单](development/2026-12-15-viewport-menus.md)可切换 Maya 和 Blender。默认 Maya。本次会话内同步，不改模式、键位和用户布局。绑定的 Edit Bones、Pose、Weights 调整到各自章节开头。
- [W、E、R 选项](development/2026-12-15-gesture-feedback.md)可以打开仅剩页签的侧栏，再次使用恢复之前的页签和宽度。修复显示工具页后延迟按左键被面板动画打断的问题。Q、W、E、R 当前工具环显示中心圆点。未接入“保留子级”或新建模算法。
- 新增 VM-01～05、TS-06～08、GF-01～03，保留前批全部 428 项状态。实机鼠标、高 DPI、实际插件和自定义工作区仍待人工。
- 原生 152 项和 Python 40 组 417 项通过。GUI 实测覆盖 34 次工具侧栏手势、菜单切换、原生回调、绑定存取与恢复。快捷键改绑、禁用、移除的独立窗口检查通过。原生入口离线核对覆盖 22 个模式、58 个标题栏菜单 ID、156 次标题栏与 448 次菜单体绘制。
- [下载预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-gesture-feedback-preview) · [验收及公开校验](compatibility/2026-12-15-gesture-feedback-acceptance.md)

## 2026-12-15 · 右侧工具面板、对象模式空白右键和径向返回

- W、E、R 菜单末行分别打开移动、旋转和缩放的[工具设置](development/2026-12-15-tool-sidebar.md)。再次调用会恢复之前的右侧栏页签和显隐。尊重手动切页、分屏与四视图。沿用当前工具的 Ctrl+Shift+右键入口。没有新增默认键位。
- 三个工具选项已接入，剩余 183 个工具灰项按已有计划编号显示具体中英文说明。三维视图的 World 显示为“世界”，保留环境数据块及用户对象名称的原文。

- [空白右键](development/2026-12-15-empty-rmb.md)按 Maya 2026.2 的上下两向显示。在 3D 视窗对象模式，没有选中也没有命中对象时向下划选全选。上方完成工具保留灰项和双语说明。相机、灯光、已有网格目标、编辑模式和其他编辑器沿用原入口。空白菜单不加入中心按钮的配置列表。
- 复现并修复 W 从上方 Symmetry 退回父环中心左下边缘后，原地松开会把 World 改成 Object 的问题。回退后主动再划选仍可改变轴向。[返回规则](development/2026-12-15-radial-dwell.md)
- 公开清单新增 ER-01～06、RD-08、TR-01 和 TS-01～05。P-08、C-07 保留原人工记录转入历史。共 428 项，其中当前 411 项、历史 17 项。实机鼠标和高 DPI 仍待人工验证。
- [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-empty-rmb-preview) · [验收记录](compatibility/2026-12-15-empty-rmb-acceptance.md) · [源码与校验值](compatibility/2026-12-15-empty-rmb-preview-snapshot.json)。原生 148 项、Python 335 项、15 组界面测试通过。公开包重新下载并复测，测试页在线文件与发布提交一致。

## 2026-12-15 · 径向子菜单停留与 Q 四向选择

- W 按住左键快速穿过下方 Select 可直接进入 Selection Constraints。只有在同一径向目录停稳后才进入子环。试用值为 140 毫秒和 3 逻辑像素，沿用窗口自身定时器。外延停留展开后原地松键不再误切换为框选工具。普通列表、直接点击、四视图和 18 像素行高保持。[交互设计](development/2026-12-15-radial-dwell.md)
- Q 按住左键采用 Maya 2026.2 实测四向。向右套索，向左绘制选择，向上对称，向下进入选择子环，随后左上框选、左下清空选择。根环下方提供选择约束和变换约束目录，未实现项保留灰显。当前选择工具的 Ctrl+Shift+右键共用同一目录。[目录与证据](development/2026-12-15-root-catalog-check.md)
- 4 组 143 项原生测试、19 组 151 项 Python 测试通过。隔离 GUI 模拟输入确认快速穿过、原地停留、外延释放、重唤、撤销、四向与空斜角、双语、单视图和四视图。更新测试中沿用旧行高的文字识别和 Windows 64 位窗口句柄声明。
- [人工测试](compatibility/2026-10-12-tests-by-entry.md)新增 RD-01～RD-07、Q-01～Q-03，均待测。HC-09 转历史，保留全部原编号及人工结果。实际手感和高 DPI 设备仍待反馈。
- [Windows 预览与验收记录](compatibility/2026-12-15-radial-dwell-acceptance.md)已发布。补齐 maya-content 命令行入口及两组菜单图像测试的紧凑行高识别。公开包重新下载并解压后复测通过，线上测试页 6 个文件校验一致。

## 2026-11-24 · MWK 迁移筛选与 Maya 原生核对（研究归档）

完成 [MWK v0.22.0 可迁移部分筛选](development/2026-11-24-mwk-maya-migration-audit.md)，固定参考提交并校验 16 份源码；在隔离 Maya 2026.2 中使用合成 Qt 输入、原生 popup 查询与截图核对。10 个按下时场景的 68 个方向槽位与 MWK 相符，同时记录正文、可用性、独立 Options 的具体差异。公开保存脱敏目录和三张应用截图；此研究目录用局部 Git 属性保存普通 PNG，避免公开 fork 拒收新增 LFS 对象，不改其他资源规则。

优先候选为径向子菜单“快速穿过不误开、停留后展开”；QWER 持键重复 LMB 已核对，Axis 已有对应机制，只需补测试。布局器、Esc 策略、Space→File 父菜单生命周期不据未完成的核对直接迁移。

验证：16/16 源码 Git blob SHA、4 组 QWER 重唤、10 个精确活动 popup / 306 条根记录及脱敏数据关联已核对。合成事件不替代物理操作；Esc、File 父层、完整底边/DPI 与命令效果仍未核实。本批只有文档和观测数据，没有运行时改动、构建或新试用版本；公开测试目录及人工结果不变。

## 2026-10-29 · 自定义属性参数窗口交付

**当前交付：自定义属性参数窗口修复预览。** 版本 `axismeld-2026.10.29-custom-property-preview`；[下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.29-custom-property-preview)。 [本批验收](../docs/compatibility/2026-10-29-custom-property-acceptance.md) · [集中指纹与验证快照](../docs/compatibility/2026-10-29-custom-property-preview-snapshot.json)。

继续以 UI、交互和 Maya 2026 默认快捷键为优先；新增建模、Skin/Skeleton、UV 算法保持暂停。 CP-01～CP-05 与原 PN-01～PN-06 继续待人工；物理鼠标操作、物理 F3 搜索、双语和高 DPI 可读性及完整视觉布局仍待人工验收。

- Edit Attribute 打开或无改确认时保留 FLOAT、INTEGER、BOOLEAN、STRING 的名称、类型和值，布尔类型先于整数判别。
- Property 下拉切换后同步所选项草稿；切换、取消和打开不写回场景数据，Delete Attribute 使用当前所选项。
- 首次确认核对原窗口、场景、View Layer、对象和模式；来源变化、属性失效或类型不支持时取消写回，并保留显式 EXEC 参数及原生 Undo/Redo/F9。

验证：本批针对性 Python 5 组/63 项；最终安装 GUI 记录 21 条（含 complete；simulated-native-events）、独立解压运行 GUI 记录 21 条（含 complete；simulated-native-events）；网站浏览器 14 项通过。发行目录 6533 文件/154 选定资源；stage/extract、匿名下载、公开包 factory 与 Pages 六资源逐字节核验通过。

待人工：CP-01～CP-05 与原 PN-01～PN-06 继续待人工；物理鼠标操作、物理 F3 搜索、双语和高 DPI 可读性及完整视觉布局仍待人工验收。

下方既有日期记录保留为历史；当前版本以上段和本批快照为准。

## 2026-10-29 · 属性导航交付

**当前交付（2026-10-29）：Transform / Modifiers 属性导航预览已发布并核验。** 在现有界面中打开 Blender 原生变换与修改器属性，保留中英文显示、18px 伴随列表与现有交互；不增加建模算法。 [下载完整预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.29-property-navigation-preview)；功能/native 源码 `45a5a51a01925164f11dcf4ce1ecbb8be217dced`，固定 Blender 5.4 Alpha upstream `754ebe3c4b4e1402a159df6e1e58823cc93ef887`。

10 组 127 项针对性 Python、当前真实事件 hotbox-repost、最终安装和独立解压副本各 14 项 GUI、本地网站 14 项浏览器检查通过。完整包 6,533 文件、154 选定资源，stage/extract、匿名下载和公开包工厂启动通过。ZIP 280,173,712 字节，SHA256 `88c3a3728bed8f3d83fd6229545a06493c071ffc4e458b27c482cff048027858`；EXE SHA256 `e85cc631490981c0a4893ffd6fe60b4bc70c2534108c21c181219c86772a74a4`。本批为 Python 改动且 buildinfo OFF，EXE hash 与双语基线相同；如实记录，不称独立可复现重编证明。

公开目录 400 项（当前 386、历史 14），47 项仅为历史已测；当前初始待测 339、全表初始待测 353。本批新增 PN-01～PN-06，六项均待人工；既有编号与人工结果保留。

实际 GUI 验证覆盖原生 RNA 属性与 operator/Undo：最终安装候选 14 项、独立解压运行副本 14 项通过；物理 F3 键盘搜索和字段鼠标编辑未自动化，仍待人工。启动截图存在覆盖视窗的启动模态框，不能据此宣称全部视觉布局已验清。

继续 UI、交互与 Maya 2026 默认快捷键优先；新增建模、Skin/Skeleton、UV 算法暂停。后续可按用户反馈改进既有 Options 体验，不自动开启新算法开发。

公开 Pages 本批六资源已逐字节核验通过，提交 `22f6ad60ddac2261e44ac26e64540dc8b390f74b`；最终网站配置下 14 项浏览器检查通过。 详见[本批验收](compatibility/2026-10-29-property-navigation-acceptance.md)与[发布快照](compatibility/2026-10-29-property-navigation-preview-snapshot.json)。

当前人工维护且按入口分组的 tools/testing_site/catalog.json 是公开目录权威来源。不要运行旧 tools/utils/axismeld_public_test_catalog.py 导出：它遗漏多段 BI 编号和新组，会把当前目录回退；同步维护人工 ledger 与按入口索引。

入口为 Space → Windows → General Editors → Blender Object Properties → Object Transform Properties / Modifier Properties；两项同名操作也注册到 Blender F3 搜索，不增加默认快捷键。Transform 进入原生 Object 页既有 Transform 区，Modifiers 进入原生 Modifier 页，保留面板折叠状态，只切换目标属性页并清空其搜索过滤。

目标来自发起窗口、场景和 View Layer 中当前已选中的活动对象；只复用同窗口可见 Properties，优先当前 Properties，再按面积和位置稳定选择。仅接受真正未固定或已固定同一对象的区域；其他对象/数据块固定不改、不解锁。不满足来源、选中对象、对象类型或合适属性区域时取消并给出原因，不替换编辑器、不新开窗口、不改布局/选区/模式/场景数据；导航不增加场景 Undo/Recent，实际字段编辑使用原生 Undo。

本批修复原生 pin 状态判定：仅 use_pin_id=False 而 pin_id 仍残留另一对象时，Blender 原生上下文仍可能使用该 pin_id，不能按“未固定”处理。现在要求 pin_id=None 且固定标记关闭，或 pin_id 就是目标对象；不清除用户固定状态来绕过门禁。

GUI 测试夹具也单独修正：用于多窗口隔离的窗口改为 wm.window_new_main()，避免子 wm.window_new 随父窗口同步场景而污染来源断言；夹具解除固定时同时核对/清空 pin_id。这些是测试场景搭建修正，与上面的产品 pin 判定修复分开记录。

以下原日期记录保留历史证据；当前交付与计数以上段及本批快照为准。

## 2026-10-13 · 中英文界面与按钮翻译（已公开交付）

本批按[双语界面设计](development/2026-10-12-bilingual-ui.md)收敛现有 GUI；标签保留 `axismeld-2026.10.12-bilingual-ui-preview`。详细范围与证据见[本批验收](compatibility/2026-10-13-bilingual-ui-acceptance.md)。

- 语言选择只保留 English（`en_US`，ID 1）和简体中文（`zh_HANS`，ID 13），默认英文；复用 Blender 原生简中词库并补齐固定热盒、伴随菜单、Modeling/Rigging、Options、灰项说明、偏好及内置 Rigify。专名、数字、格式与快捷键保持项显式登记，英文回退不计作翻译完成。
- 原生测宽、绘制、Views 紧凑标签与说明排版使用同一实际译文，Python 菜单按正确上下文测量；不改变命令绑定、菜单层级、灰项能力或 Options 默认参数。内置工作区只翻译显示标签，实际数据名称、旧“建模”识别和用户路径保持；默认 Blender 键位与 Layout 保留。
- 伴随列表仍为 18 逻辑像素，四视图间隔、不折叠/不滚动、底部对齐和无完整空白时隐藏说明的规则保持。只安装简中 MO 和两项语言清单，保留字体栈；旧 Automatic/其他 locale 安全回退英文，原简中/英文保留。
- 最终新原生 build-attempt-03 和干净安装通过，安装清单 6,529 个文件、候选 153 项选定资源；原生 2 组 114 项、Python 7 组 90 项通过。真实翻译运行时覆盖 3,737 个固定源词，129 项原生按钮检查及英文往返通过。旧偏好 baseline-05 的 5 种种子与 verify-04 的 7 次新进程验证全部通过。
- 既有 hotbox-repost/context-entries/tools 三套回归和最终双语 GUI 的 52 条记录通过。中文说明在 840×480、150% 下全长 3 行可读，200% 无空白时不新增说明像素，真实全屏恢复后重新显示；英文 100%/150% 的伴随列表为 18/27px，方向按钮相对既有基线不变。 实际截图中按钮内边的 88 项净间隔与同语言/缩放的 Views 标杆比较通过，未读取原生布局坐标代替实际按钮。
- 中文偏好保存后独立重启通过；用 `wm.read_homefile(use_factory_startup=True)` 重载工厂启动布局并保留已保存 prefs 与语言，工作区实际名称及 Modeling 识别通过。这是保留偏好的工厂启动重载，不是重置全部偏好；后台 predicate 的真实数据上下文检查也不冒称 GUI 已切换。
- 公开目录为 394 项（当前 380、历史 14），保留 47 项历史已测标记；当前初始未测 333、全表初始未测 347。本批新增 49 项 BI 验收，新增标记共 50 项（含保留 GU-28）。既有编号与人工结果保持，自动化不替用户勾选。 本地网站 14 项浏览器检查通过；公开网页构建版本与下载链接已更新，并完成六资源核验。

完整[双语预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.12-bilingual-ui-preview)已发布；功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，ZIP 280,173,522 字节、SHA256 `ecac6396176d6628141239070fc786672dfe20e4c475b7f9cdc6d9103fe91367`，EXE SHA256 `e85cc631490981c0a4893ffd6fe60b4bc70c2534108c21c181219c86772a74a4`。6,532 个发行文件、153 项选定资源、独立解压/工厂启动、匿名重下载及公开包 3,737 源词运行时通过；Pages `af31ae30e55c79781b3ff42e8d811d2f71ca7725` 六个资源逐字节一致。 详见[发布快照](compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)。旧预览包保留，人工状态不由自动化修改。

人工仍需逐热盒/菜单检查中文术语、完整可读性、右侧齿轮、灰项原因、鼠标手感与显示缩放；生产 Rigify、第三方 Feature Set 和任意动态资产规模保持独立验收。新增算法继续暂停。

## 2026-10-12 · 测试清单按热盒与菜单归类

- 公开测试页改按具体热盒、具体菜单、跨入口共用检查及其他模块组织，分类筛选框与列表标题采用相同入口名称。
- 测试ID、操作步骤、预期、历史标记和已有人工结果保持；跨入口条目只保留一份，浏览器记录继续按ID保存。仍使用18px预览包。
- 按入口的[分类索引](compatibility/2026-10-12-tests-by-entry.md)与原人工总清单同时保留，便于逐组检查和追溯历史批次。
- 345项归入60类（14类热盒、29类菜单、14类通用检查、3类其他模块）；编号覆盖、逐项原文/状态保留、静态与状态检查通过，隔离浏览器14项检查通过，包含全部入口筛选、分页标题、旧记录保留与390px窄屏。
- [公开测试页](https://angelhob.github.io/AxisMeld/)已发布：Pages提交`43f99be978a14895be5c02cfb80c5f607ad3900d`，6个公开资源与提交逐字节一致。热盒与菜单实际操作结果仍由试用者记录。

## 2026-10-11 · 热盒下方列表18像素

- 按试用反馈，将伴随列表及级联普通行高由16改为18逻辑像素，分隔4.5、Options宽18；字体、图标、列宽与留白同步放大12.5%。150%界面缩放对应27像素行高。
- 周围方向按钮、四视图间隔、普通菜单及现有全部条目、独立齿轮、取消和底部避让保持。
- 6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过；候选、解压包与公开下载工厂启动通过。实际范围见[本批验收](compatibility/2026-10-11-18px-companion-acceptance.md)。
- 新增GU-28待人工；GU-27转为历史，原编号及人工结果保持。目录345项（当前331、历史14），当前初始未测284。

完整 [18px companion preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-18px-companion-preview) 已发布；源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`，基于既有 Blender 5.4 Alpha。ZIP 303,157,284 字节，SHA256 `c7937d5fa1b29c723db91ffbbcf64b600983f3a9ba3b67566d4b343a516771f6`；EXE SHA256 `1771b999626225aaeecf2e911f7cd8d06149d466485679bc136cd1fe961324fc`。6,572 个发行文件、145 项选定资源通过干净解压审计；解压包 factory 与 100%/150% 列表 GUI、匿名重下载后的校验/解压/factory 通过。[发布快照](compatibility/2026-10-11-18px-companion-preview-snapshot.json)保存精确指纹；旧预览包保留。

本批 Pages `b448822d223e` 的6个公开资源已与提交内容逐字节核验一致；网页新增GU-28，旧人工结果保持。

## 2026-10-11 · 热盒下方列表16像素

- 按试用反馈，将伴随列表及级联的普通行高从21.6改为16逻辑像素（100%界面缩放），分隔从5.4改为4；字号、图标、列宽与右侧Options沿同一局部比例同步。高DPI仍遵循Blender界面缩放。
- 周围方向按钮、四视图间距、主热盒栏和普通原生菜单保持；全部条目、独立齿轮、底部避让和取消规则保留，不折叠、不滚动或随窗口再次缩小。
- 6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过；候选、解压包与公开下载工厂启动通过；网页目录和状态校验通过。实际范围见[本批验收](compatibility/2026-10-11-16px-companion-acceptance.md)。
- 首轮 repost 失败源于小字号全屏模板误识别，原始失败日志保留；观察器改为限定真实子列并保持原阈值，最终结果读取本批发布配置指定的 GUI 回执。这项测试观察器修正不计为产品修复。
- 新增待人工GU-27；GU-26的旧90%尺寸方案保留为历史。目录344项（当前331、历史13），47项历史已测及既有人工结果保持，当前初始未测284。

完整 [16px companion preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-16px-companion-preview) 已发布；源码/native `89fec688b9dd2f0c95f6a814488cd70733b29893`，基于既有 Blender 5.4 Alpha。ZIP 303,157,273 字节，SHA256 `b52299370b7a1e2d41e2f528323868042ae0cea376bba01bc19851fe11120e40`；EXE SHA256 `4878173623cef3b3485e088c2b1b909a0a57107f7193ffe3fca7de3cf8573240`。6,572 个发行文件、145 项选定资源通过干净解压审计；解压包 factory 与 100%/150% 列表 GUI、匿名重下载后的校验/解压/factory 通过。[发布快照](compatibility/2026-10-11-16px-companion-preview-snapshot.json)保存精确指纹；旧预览包保留。

本批 Pages `43d73f2bff6ce309d426ea5df0010782381d1773` 的6个公开资源与已推送Git对象逐字节一致；目录和状态检查通过。GU-27仍待人工，既有结果保持。

## 2026-10-11 · 热盒下方列表缩小

- 按用户明确选择，只将热盒下方的伴随列表及其级联子菜单缩为原尺寸的 90%。文字、图标、行高、留白和右侧 Options 同步；周围方向按钮、四视图间距、主热盒栏和其他原生菜单保持原尺寸。
- 固定列表行高由 24 调为 21.6，绘制与点击使用同一矩形；保留全部菜单内容、底部避让、灰项保护和说明无空间时隐藏，不因窗口变小继续缩放、不折叠或滚动。
- 新增 3 项几何回归先 RED 后 GREEN；6 组 42 项相关 Python、2 组 114 项原生测试、5 组既有 GUI 回归及新构建工厂启动通过。新增真实截图观察器在旧版实际失败、新版 100%/150% 通过，列表宽度约 90%，周围按钮归一化像素矩形完全一致；完整预览包已发布并完成匿名下载启动核验，证据见[本批验收](compatibility/2026-10-11-compact-companion-acceptance.md)。
- 新增待人工 GU-26；目录 343 项（当前 331、历史 12），47 项历史已测记录和既有人工状态保持，当前初始未测 284。新增功能开发继续暂停。

完整 [Compact companion preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-compact-companion-preview) 已发布；源码/native `7ebc757ae0826bce1506174f14e639344553423e`，基于既有 Blender 5.4.0 Alpha。ZIP 303,157,268 字节，SHA256 `47b59ad6547b23eb045e52f1dbfed2f8b8f57069169caa98b6f4bd33e127d113`；EXE SHA256 `dff87613bb00e70594023312a0cd401ab8b8dd599fdd7fdf4a509f8cdfa34cdf`。6,572 个发行文件、145 项选定资源通过干净解压审计；解压包 factory 与 100%/150% 列表 GUI、匿名重下载后的校验/解压/factory 通过。[发布快照](compatibility/2026-10-11-compact-companion-preview-snapshot.json)保存精确指纹；旧预览包保留。

本地网站静态与状态检查通过；Pages `01fbd41b47e6` 的 6 个公开资源逐字节核验通过。本批仅更新目录和发布配置，未重记历史浏览器检查为当前结果。

## 2026-10-11 · Blender 5.4 主干同步

- 将官方 main `754ebe3c4b4e1402a159df6e1e58823cc93ef887` 合入开发分支，保留非变基合并历史；原基线 `18d84097b4f859582afdec57eece2ae880371adc`，982 个上游提交。Windows 库同步到精确 `aa0c5db72fa9488bb685bdddbede780d19f483f5`，默认分支只同步首页。
- 窗口标题冲突适配上游 `fmt::memory_buffer` 接口，同时保留 AxisMeld 产品名与版本。原生 Project 设置跟随上游；Loop Tools 的新增原生入口通过既有 Edit Mesh → Transform 分类继承，不增加 Deform/Generate 根菜单。
- 原生键位继承 497 → 499、受保护 keymap 186 → 187；两条增量来自 Grease Pencil Carver。AxisMeld 58 个默认命令、60 条含别名绑定、七根 Modeling 菜单和冻结 Maya 参考保持。顶栏测试增加真实 Project 上下文分支。
- 新增 GU-23～GU-25 主干回归，与 GU-22 一起待人工；目录 342 项、当前 330、历史 12，47 项历史已测保持，当前初始待测 283。详情见[主干验收](compatibility/2026-10-11-blender-main-acceptance.md)。

### 最终自动验证


- 42 组 415 项纯 Python、8 组 144 项原生，另有 4 组 CLI（profiles 18 项、Blender input 11 项；profiles 与纯 Python 重合，不累加），15 组 GUI 回归、5 组 bpy 功能及 factory、5 个说明矩阵组合全部通过；GUI 与说明矩阵分别计数。
- GUI suites：modeling-viewport、menu-shortcuts、menu-options-navigation、menu-options-access、menu-options-geometry、modeling-disabled-reason、hotbox-repost、context-entries、temporary-snap、history-hotbox、tools-modifiers、tools、full-menu-lifecycle、file-window、release-cross-window。
- 145 项资源、6,572 个发行文件通过静态审计；解压包 factory/说明 GUI 与匿名下载 factory 通过。
- 本地网站静态/状态检查及 12 项浏览器检查通过；Pages 实际字节核验见下方交付。
- 输入现状：58 默认命令、60 条含别名绑定、7 个操纵器辅助入口、3 个原生模态持键入口、499 条原生继承、45 条移除、187 个受保护 keymap；基准/生成 keymap 为 281/282。

### 发布与交付


完整 [Blender main preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-blender-main-preview) 已发布；源码/native `7beedde071ca5eaa8fce6090f01cf2ddd40b6804`，基于 Blender 5.4.0 Alpha。ZIP 303,157,226 字节，SHA256 `f3692f9813cb6c7d144a371e42768229591b89ca5944671a8c886e62d4ae0a52`；EXE SHA256 `0a4de344f93bafcea9414668746fe1fa0d2fec5dd1bc0b62d86ae3a9acbd56a9`。6,572 个发行文件、145 项选定资源通过干净解压审计；解压包 factory 和实际说明 GUI、匿名重下载后的校验/解压/factory 已通过。本地网站 12 项浏览器检查通过，Pages `9fc6257e35e4` 的 6 个公开资源逐字节核对通过。[发布快照](compatibility/2026-10-11-blender-main-preview-snapshot.json)保存精确指纹。旧预览包保留。

## 2026-10-11 · 极低窗口说明避让

完整 [GUI short-window preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-gui-short-window-preview) 已发布；源码/native `665cb38b123d89d273d6f68e2c748a258abfff47`。ZIP 297,083,907 字节，SHA256 `d49d7fd4a11bb4cdb54e8931c4391deb0a7d07661d64ea22e3e6341c4645d766`。6,498 个发行文件、145 项资源通过干净解压审计；解压包工厂启动和实际说明 GUI 通过，匿名重下载后再次核验 ZIP、解压和工厂启动。本地网站 12 项浏览器检查通过；Pages `c2904572e2ad` 的 6 个公开资源逐字节核对通过。[发布快照](compatibility/2026-10-11-gui-short-window-preview-snapshot.json)保存精确指纹。旧预览包保留。

- 热盒说明保留可用的原位置；没有完整横向空带时，按实际菜单背景、方向按钮、Options 和保留父级寻找二维空白，并重新测量完整文字。菜单布局、字号、命中与释放规则保持。
- 按用户明确选择，完全没有空间时暂不显示说明；窗口恢复空间后应完整显示。禁止回落到覆盖菜单的位置，不折叠、滚动或删减菜单。
- 旧版 840×480、150% 的 Duplicate Special 实际截图复现覆盖；新版本通过完整说明与菜单零交叠检查。94 项纯 Python、4 组 133 项原生、5 组 GUI 回归及 5 个说明矩阵组合通过；含无位置抑制和实际放大后的同一说明恢复。完整证据见[本批验收](compatibility/2026-10-11-gui-short-window-acceptance.md)。
- 新增待人工 GU-22，目录 339 项、当前 327、历史 12；47 项历史已测和既有结果保持，当前初始待测 280。随后进行独立的 Blender 主干合并与新构建验证；本批说明修复不能代替主干兼容性证据。

## 2026-10-11 · 建模灰项与热盒重复唤出

- Modeling 不适用的原生菜单项保留名称和图标，增加所需视窗、模式或活动对象的说明；阻止无对象时灰 Extrude 悬停预览触发 `NoneType.data`。UV 九项、Modifier 条目和可用上下文的原生参数、poll、扩展回调保持。
- W/E/R 保持按下期间，一次 LMB 操作结束后清空旧伴随子菜单路径，下一次 LMB 从根目录重新唤出；保留灰项/原点取消、World 实际设置与 History 队列。
- 针对性验证通过 94 项纯 Python、42 项原生和 7 组实际 GUI；其中 W/E/R 重复唤出覆盖 9 组、18 次 LMB，Modeling 灰项与有效上下文恢复覆盖 4 个场景。完整结果与发布状态见[本批验收](compatibility/2026-10-11-gui-interaction-polish-acceptance.md)。
- 新增待人工 GU-20～GU-21；目录 338 项、当前 326、历史 12，47 项历史已测及其他结果保持，当前初始未测 279。完整 [GUI interaction preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-gui-interaction-preview) 已发布；源码/native `534eec00698397cc55e27f23f3575e6d4894331a`。ZIP 297,076,617 字节，SHA256 `271fb168454b8f3413dc4f73114a1c941883823eac67d40decde1a9b2b82fa76`。6,498 个发行文件、145 项资源通过干净解压审计；解压包工厂启动和 Modeling 灰项实际 GUI 通过；匿名重新下载后再次核验 ZIP、解压和工厂启动。网站 12 项浏览器检查通过，Pages `185800d9799c` 的 6 个公开资源逐字节核对通过；[发布快照](compatibility/2026-10-11-gui-interaction-preview-snapshot.json)保存指纹。旧预览包保留。

## 2026-10-11 · 菜单快捷键、灰齿轮导航与窄窗说明

- 菜单正文按捕获来源视窗查询真实用户快捷键，支持重绑、禁用及删除；保留原执行 token，组合键文字与右侧 Options 区域独立。
- 上下方向键跳过同排灰色辅助齿轮；普通灰正文、启用 Options、纯图标组和 Blender 原生导航保持。真实 Normalize 参数仍可通过键盘打开。
- 热盒长说明按窗口像素宽度及实际字体换行，增加主题底板并优先避开菜单；不改变完整菜单、底部对齐、热盒几何或命中。极低窗口没有足够空带时仍可能覆盖菜单，作为明确边界保留。
- 已通过 81 项纯 Python、42 项原生、快捷键/导航/Options/几何实际 GUI，以及窄窗 100%/150% 和宽窗长说明检查；详情与最终发布状态见[本批验收](compatibility/2026-10-11-gui-menu-polish-acceptance.md)。
- 新增待人工 GU-17～GU-19；目录 336 项，当前 324、历史 12，47 项历史已测保持，当前初始待测 277。自动化没有改动人工结果。完整 [GUI menu preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-gui-menu-preview) 已发布，源码/native `74dd7159d3a2481780915e065e0bd63312cbdaa0`；297,074,985 字节 ZIP 匿名下载、解压和启动一致。网站更新 336 项目录，12 项浏览器检查通过，Pages `00ca645b2bf6` 的 6 个公开资源逐字节核对通过；详见[发布快照](compatibility/2026-10-11-gui-menu-preview-snapshot.json)。


每批开发完成时更新本文件并与代码一起推送 GitHub。记录功能与修复、验证结果、待人工测试编号；历史日志保留。

## 2026-10-11 · GUI 改键与灰项提示

- 工具热盒保存实际触发修饰键，自定义 Ctrl 组合键不再在首次移动时提前关闭；保持反复 LMB、触发键/修饰键释放、失焦取消和默认 QWER/Space 行为，未改布局或算法。
- Keymap 首选项使用集中语义标签显示和搜索各功能名称；operator 标识符、原名称、按键搜索、未知命令回退及原生展开编辑保留。
- Rigging 原生灰项增加实际上下文原因 tooltip；仍是不可执行按钮，错误上下文不展开原生子菜单，不修改模式或选区。链接骨架数据的已有例外保持。
- 新候选验证通过：8 组 80 项纯 Python、2 组 42 项原生、16 项真实 RNA；6 组 GUI 和 1 组 profiles 后台回归通过，含实际快捷键展开/搜索和灰项悬停截图。旧版 Ctrl 改键失败→新版通过；两项 Python 修复也保留红→绿记录。145 项运行资源与源码一致，独立审查未发现可操作缺陷。
- 新增待人工 GU-14～GU-16；目录 333 项、当前 321、历史 12，47 项历史已测及原记录保留，当前初始待测 274。菜单快捷键提示、灰齿轮键盘导航、窄窗长原因说明和 Modeling 灰项一致性留作下一批 GUI 候选问题。
- 发布与验证边界见 [本轮验收](compatibility/2026-10-11-gui-input-polish-acceptance.md)。完整 [GUI input preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-gui-input-preview) 已发布；源码/native `3a614cad8a1bd4df8d05049f6f051d47bfef62e3`，ZIP 297,074,164 字节，匿名重下载/解压/启动一致。公开页同步 333 项目录和新版本，12 项浏览器检查通过；[发布快照](compatibility/2026-10-11-gui-input-preview-snapshot.json)记录指纹。

## 2026-10-11 · 当前 GUI、热盒与临时输入收敛

- 补齐 Ctrl+RMB 转换、Ctrl+Shift+RMB 当前工具、Edit 空选择只读捕获与提交；转换复用已有能力，Face Path 保留两面/Face域条件和适配说明。
- 原生操作结束回调恢复 Bevel/Crease 等独立模态取消前的空选择；通过 UID、几何和当前选择重新查找 BMesh，运行期状态不保存到 DNA/Redo。菜单打开/悬停/取消不改场景。
- 增加 A+LMB History Operations 八方向；LMB 松开排队、A 松开执行，未 posted 才 Frame All；队列绑定活动对象/完整选集/数据身份，改变目标即取消，不转移旧操作。
- 原生 X/V/J 临时吸附覆盖预持键、Ctrl、重叠键、模式切换、松开/确认/取消及失焦；恢复持久设置与原生 Redo 基线，其他编辑器/键位预设保持。Grease Pencil 绘画工具免于 Modeling 键位过滤。
- 固定菜单逐级核对，9 个无内容/无提供器动态目录用原名、图标和原因灰显；非空灰目录与真实原生提供器保持。输入参考原 18+2 项闭合，生成审计更新为 58 默认命令、60 绑定、3 原生模态持键与 186 个受保护 keymap。
- Space → File 仅开放 Open Scene / Save Scene As，精确临时 token 覆盖原生脏场景/图片确认链和文件窗口释放；其余 File/Window 与独立 Options 边界保持。
- 新增完整 native 包只读审计，核对已提交源码、全文件清单、144 个资源、CRT/shared DLL、许可证、隐私文本和 ZIP 路径冲突；保留原固定 native 打包器保护。
- 当前 40 组、354 项纯测试、8 组139项原生测试、11项 Blender RNA 与7条真实 File GUI 流程通过；统一最终候选另有18组回归全部通过（17 GUI + 1 后台 profiles），每组前后 exe hash 一致。新完整 [GUI preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-gui-preview) 已发布，功能源码/原生同为 `41d71f26ccf12be5addd5c3453106bfa66f8de5f`；完整ZIP约297MB。干净解压、portable/factory、3组关键GUI、匿名公开重下载及启动通过；网站12项浏览器验证和线上330/13目录核对通过。完整[构建/包指纹](compatibility/2026-10-11-gui-preview-snapshot.json)与最终回执见 [GUI 验收](compatibility/2026-10-11-gui-completion-acceptance.md)。代码审查发现的模态取消、Face Path、预持 Ctrl 和排队目标身份问题已修复；实际 GUI 不以纯测试代替。
- 新增待人工 GU-01～GU-13：目录330项、当前318、历史12、历史已测47、当前初始待测271；旧编号和结果保留。D/C/F12/1/2/3、Shift+J、动态提供器和新算法边界明确保留，不通过近似绑定假称完成。

## 2026-10-11 · U0 当前输入清单与模式冲突提示

- 新增可重复生成的[当前输入对照](compatibility/current-input-audit.md)与 JSON：直接运行真实 Industry Compatible / AxisMeld 生成器，记录 56 个默认命令、58 条含别名输入、7 条独立操纵器入口、489 条原生继承及 53 条移除项；检查 177 个非目标 keymap 保持。保留区域、事件值、顺序和执行属性，`--check` 检查源码漂移，不读取个人配置。
- 修复插件诊断把 Object Mode 与 Mesh 互斥模式误报为冲突的问题；共享视图与工具 keymap 的潜在冲突继续提示，不修改插件项或实际键位。默认、Move 重绑定和禁用 Redo 三组生成结果与修复前一致。同步纠正 QWER、Space 和组件指针目标的旧元数据描述。
- 验证：12 项审计、18 项输入、6 项工具热盒、4 项组件热盒、10 项建模目录测试，共 50 项 Python 测试通过；独立安装实例另有 4 项真实 Blender RNA 验证通过，包括当前源码与生成文件一致。回归包含原误报和审计遗漏的红→绿证明。
- 新增 [IN-01～IN-03](compatibility/2026-10-11-input-diagnostics-acceptance.md) 待人工；统一目录 317 项（当前 305、历史 12），保留 47 条历史已测试及原结果。公开目录同步，新增项明确要求包含本轮修复的开发构建；当前下载仍为 9 月 17 日 Skin preview，本批没有新 ZIP、原生编译或 GUI 验收。
- U0 只完成输入切片。已存参考中 38 条仅文本同名、18 条需核对正文、2 条需核对符号；菜单、持键事件及真实手感仍待 U0–U3 收敛。Alt+LMB 双击与 Measure/X 的继承差异保留调查，不据静态同键直接改行为，也不恢复 A2 功能开发。

## 2026-09-29 · 用户更正：UI、交互与快捷键优先

- 按用户最新决定暂停新增功能，取代本日早先的 A2 Influences 优先建议。已交付 A1 保持，Influences、绑定/解绑、镜像/复制、Skeleton、建模新算法与完整 UV 能力后置；灰占位继续保留。
- 更新 AGENTS、ROADMAP、CURRENT_ISSUES、HANDOFF 与跨机提示词；当前顺序为 U0 对照表 → U1 菜单/布局 → U2 热盒/鼠标交互 → U3 默认快捷键/上下文冲突。新增 [UI/输入阶段入口](development/2026-09-29-ui-interaction-shortcuts.md)，记录首批只读审计发现、来源、范围与验证边界。
- 本轮重跑输入配置 14 项、工具热盒 6 项、组件热盒 4 项，共 24 项通过；未修改产品代码、默认键位或发布包，未运行 GUI。此结果不代表完整 Maya 对齐。
- 人工验收编号和原结果保持；没有新行为，因此不新增重复测试项或改动公开 catalog/Pages。完成本阶段后先报告边界，由用户决定恢复功能开发，不自动跳回 A2。

## 2026-09-29 · 同步远端进度并明确 A2 入口

- 从本机 `96e0ce6dd08` 快进至远端 `f9d388a6bb35`，接收 A1 实现/发布、Hotbox 测试构建依赖修复及新环境原生验证等四个提交；不重复开发已经交付的 Normalize/Prune。
- 校正 ROADMAP、CURRENT_ISSUES 和跨机接续文本：独立环境原生构建已完成；尚未闭合的是新 native 的完整打包发布链和统一自动化。当前公开包继续使用 Skin weights preview，不能把本机新 native 构建记录当作已发布新版。
- 默认分支首页的旧 Rigging 下载入口同步为已经发布的 Skin weights preview，与公开测试页一致；只同步首页说明，不合并未验收功能到默认分支。
- 明确下一批 A2 建议顺序：Remove Unused Influences → Add Influence → Remove Influence，随后独立处理绑定/解绑。首项必须核查全网格权重、锁组、其他用途引用、组索引和 Undo；本轮没有实现该新功能。
- 本机同步后重新运行 36 项 Skin 计划器、5 项 Rigging 目录和 16 项菜单 UI 测试，57 项通过；菜单去向、314 项公开目录及网站静态校验通过。线上核实 Skin 发布资产与当前公开目录，GitHub 当前无开放 Issue；既有 47 条历史已测及 RG-15～RG-20 待测状态保持。
- 本轮只更新进度与交接说明，没有新建人工验收项，也没有重跑原生全量构建或 GUI；9 月 18 日的构建和运行结果仍以历史记录标注。

## 2026-09-18 · 新环境原生构建与测试前置条件

- 用 VS 2022 Community 17.14.41、MSVC 19.44.35229、CMake/CTest 3.31.6-msvc6 完成 `full developer with_tests` 的 Release 构建和独立干净安装。文档补充低并发命令、显式 `bin/Release` CTest 运行资源安装前缀，以及所选五组测试所需的既有 `tests/files` 资产。
- 修复 Hotbox 模型测试漏声明 guardedalloc 直接依赖、导致 `MEM_guardedalloc.h` 无法解析的问题；提交 `33dd3a3e591b` 只补测试目标依赖，不改变热盒交互或默认布局。
- 新 native 来源为干净源码 `33dd3a3e591b825ea983045fbb8e4f7aeb877330`，exe SHA256 为 `d4675f91773fae33b08c007d5bf050fbb0fbb4e036b8702aa7826c417dcc6cdc`。141 个 Python 资源逐字节一致；Runtime 矩阵 20 项通过、0 失败/跳过，含 19 项 Skin 数据测试和官方旧版 fixture 迁移检查。
- 原生 CTest 的 `BLI`、`guardedalloc`、`blenkernel`、`editor_hotbox`、`editor_hotbox_icons` 五组共 1,982 项通过、0 失败/跳过；这是所选核心组的结果，不是全套 Blender 测试。OptiX SDK 缺失，可选 CUDA/HIP/oneAPI 预编译 kernels 未启用。
- 新 native GUI 最终 5 项通过、0 失败/跳过（资源验证及四个 GUI 组，Skin 含 7 例）。首轮 1 通过/4 失败由桌面降为 1024 宽度、窗口标签/菜单遮挡触发，原失败记录保留；临时恢复 1920×1080 后复测通过，`finally` 已还原原 1024×768。最终未保留产品或 GUI 测试源码改动。
- 本轮是本地开发环境和构建接续，没有发布新产品版本、变更公开目录/Pages 或勾选人工验收；既有待人工测试项目保持。完整命令与验证边界见 [构建与交付](BUILD_AND_DELIVERY.md)。

## 2026-09-17 · Skin 权重整理 A1

- 在 Maya 原位置适配一次 Normalize Weights 与 Prune Small Weights，分别提供独立参数齿轮；82 条正文/33 个 Options、9 个原生入口与原层级保留，持续 Normalize 模式及其他未适配项继续灰显。
- 只处理活动网格、唯一 Armature 的变形骨组及当前模式的可见顶点范围；锁组和无关组保持。严格小于阈值修剪，支持最强正影响保留和一次归一化；全零不猜测权重，输入不可满足时整批取消。原生 Clean 的锁定/阈值/镜像/对象范围差异已明确记录，未直接重命名冒充等价。
- 修复评审发现的 F9 无变化重算恢复旧删除结果，以及 Fake User 导致单对象网格误灰显；均有红→绿证据。没有改选区/模式或 C++/默认布局资产。
- 验证：36 项计划器、19 项 Blender 数据、97 项既有菜单/输入回归通过；7 项真实 GUI 检查覆盖正文、参数、取消、F9 与一次 Undo。新机公开基线完成审计/启动/Rigify/原 Rigging GUI，仍未宣称新机全量 C++ 构建完成。
- 新增可移植的固定基线 Python 试用包组装工具，从已提交 Git blob 替换受审资源，记录 native 复用来源，保留许可与完整运行时；拒绝 native 改动和未知运行资源。去向审计采用 LF 文本指纹，避免不同换行 checkout 伪差异。
- 新增待人工 RG-15～RG-20，清单314项（当前302、历史12），保留47条历史已测试且不改人工结果。公开目录/状态与12项本地浏览器验收通过。设计见 [A1 权重整理](development/2026-09-17-skin-weight-cleanup.md)，下一批为 ROADMAP A2 Influences。

- 已发布 [Skin 权重整理 Windows x64 预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.09.17-skin-weights-preview)，对应功能源码 `bf35ab393b7c`。10项打包工具故障/完整性测试通过；新ZIP的141资源、35许可及独立解压启动/19数据/7GUI复验通过，GitHub资产SHA256与本地一致；公开指纹见本批快照。

## 2026-09-17 · 整体路线与跨机器开发交接

- 新增 [整体路线图](ROADMAP.md)、[当前问题](CURRENT_ISSUES.md)、[新机接续说明](HANDOFF.md)、[可复制 Codex 提示词](CODEX_HANDOFF_PROMPT.md)及[构建交付配方](BUILD_AND_DELIVERY.md)。区分已交付、灰占位、建议开发和人工验收；建议先推进 Skin 归一化/清理，继而影响骨、绑定、镜像复制，保留建模缺口及后续 UV 主线。
- 明确开发代码在 `axismeld/phase-2a`，默认 `axismeld/integration` 尚未集成最新实现；更新根规则与两处 README，旧架构/构建文档增加历史状态提示，避免新机器从旧分支或本机固定路径开工。
- 增加公开交接快照及可移植的 `tools/utils/axismeld_release_audit.py`。它只验证已发布 Rigging ZIP、源码资源、内嵌资产来源、许可和校验值；不依赖维护者本机回执，不是未来新构建的通用发布器。
- 本次重新验证：已发布 ZIP 的 139 项脚本资源、88 个 Rigify 文件、源码布局及哈希对应通过；错误校验侧文件和缺失资源的故障注入被拒绝。菜单去向和 308 项公开目录检查、网站状态检查及 12 项本地浏览器验收通过。
- 测试网页增加路线图与接续入口，保留现有配置、下载版本、稳定测试 ID 和全部历史结果。本次没有改 Blender 功能、没有新建人工测试项、没有重打包或移动既有 release tag；仍待新机器实际构建全链验证和既有人工验收。

## 2026-09-17 · Rigging 独立工作区

- 默认启动布局新增 Rigging，采用 Modeling 的 3D View、Outliner、Properties 布局，保留原 11 个工作区和默认 Layout；旧文件与个人 startup 不自动插入页面，可用原生 `+ → General → Rigging` 添加。
- Rigging 视窗提供 Skeleton / Skin，Blender 与 Maya 键位均可使用；工作区改名、复制后通过用途标记保留菜单。原生全局栏和 Modeling 的七个根菜单保持。
- 完整保留 Maya Skeleton / Skin 的 82 条正文、33 个独立 Options、原顺序和层级；未适配算法仍为灰色占位。新增 9 个原生入口，将骨架创建、Rigify、骨骼编辑、IK、Pose、绑定、权重和顶点组收进对应章节，不把相似操作冒充 Maya 实现。
- 复用真实原生菜单宿主，保留参数、执行上下文、资产和插件回调；补齐原生普通条目的缺省 Blender 图标，保留显式图标和 RNA 枚举行。修复本地对象引用链接骨架数据时 Pose、IK 和绑定目标被错误禁用的问题。
- 默认资产通过原生工作区激活建立窗口关联，避免仅普通 blend 可打开而内嵌工厂启动崩溃；重新编译可执行文件，工厂启动已通过。57 项菜单测试通过，独立核对 115 个 Maya 条目无缺失、重复或原内容变化，原建模目录 392 条映射保持。
- 无有效对象或模式时，原生入口显示灰色标签，避免灰色子菜单被预览时错误读取空对象；删除工作区时先解除自身屏幕引用，再释放该用户，修复工作区带自定义属性时屏幕用户被二次递减的问题。
- 最终运行验证：8 个独立 Blender 进程及原始布局关系检查通过；GUI 实际创建 29 骨 Basic Human、绑定与一次 Undo、Normalize 与一次 Undo、三个原生插件菜单宿主、添加/改名/删除工作区及独立进程重开通过。139 项运行资源与源码一致。
- 默认布局文件约 128 KB，单独改为普通 Git 二进制存储，避免 GitHub 公开 fork 拒绝新 LFS 对象导致源码无法获取；仅调整这一文件的属性，资产内容不变。
- 新增待人工测试 RG-07 至 RG-14；复杂变形质量、第三方扩展和不同显示缩放仍需用户验收。设计见 [Rigging 独立工作区](development/2026-09-17-rigging-workspace.md)。
- 发布 [Rigging 工作区 Windows x64 预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.09.17-rigging-preview)，对应源码 `617986ac1841`；独立解压与实际启动通过，GitHub ZIP SHA256 与本地一致。测试清单共 308 项，当前 296 项，最近新增 8 项；原 300 项和 47 条历史已测状态保留。
- 发布后匿名核验通过：六份网页资源、发布下载校验值与实际源码布局资产一致；线上浏览器六项验收通过，访客记录隔离、刷新持久化及反馈版本正确，未提交测试 Issue。

## 2026-09-15 · Rigify 默认内置

- Rigify 移入原生模块目录，由 Blender 启动脚本加载，工厂配置和普通启动均可直接使用；插件管理不再显示、启停或重复加载 Rigify。
- 设置入口位于 Edit → Preferences → Animation → Rigify；保留 metarig、生成器、骨架 RNA 和旧偏好存储，外部 Feature Sets 保持用户选择。
- 修复重载脚本时残留的版本升级回调；补齐偏好重读前后的外部扩展注销/注册，以及初始化失败后的清理和恢复。
- 验证：40 项菜单与插件隔离测试通过，6 个独立进程场景通过；Basic Human 实际生成 222 根骨骼、80 根控制骨和 209 个约束，保存重开数据一致；已启用/禁用/未记录 Feature Sets 的状态与回调次数已核对。
- 实际 GUI 验证通过：原生菜单创建 Basic Human、生成 Rig、Animation 中设置面板，以及插件列表没有 Rigify 或缺失提示；136 项运行资源与候选源码一致。
- 待人工测试：RG-01 至 RG-06，包含原生入口、生成操控、保存重开、旧设置、设置面板和脚本重载。清单共 300 项，保留原编号与历史结果；第三方骨架扩展和变形质量仍需人工验收。
- 本轮仅修改 Python 模块和界面脚本，沿用已验证的原生可执行文件；设计见 [Rigify 默认内置模块](development/2026-09-15-rigify-builtin.md)。
- 9 月 16 日发布 [Windows x64 内置 Rigify 预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.09.15-rigify-preview)，对应源码 `3a673dcf1e078`；重新解压启动通过，GitHub 资产 SHA256 与本地 ZIP 一致。公开测试页与仓库首页下载入口同步至此版本。
- 发布后匿名资源核验与 6 项线上浏览器验收通过，下载、RG 记录持久化、独立访客和反馈版本正确；未提交测试 Issue，原人工结果保持。

## 2026-09-15 · 固定开发交付流程

- 将“开发完成后提交并推送 GitHub，同时更新修改日志”写入项目规则，作为已获用户授权的固定流程。
- 建立本日志入口；本次仅修改文档，检查了差异和链接，无新增功能测试项。

## 2026-09-15 · 紧凑建模菜单与公开测试

- Vertex、Edge、Face 收入 Edit Mesh；建模栏保留七个根菜单，原功能、参数齿轮和插件入口保留。
- 发布[公开测试页](https://angelhob.github.io/AxisMeld/)与 [Windows 便携预览版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.09.15-modeling-preview)，支持浏览器记录、JSON 导出及 GitHub Issue 反馈。
- 清单保留 294 个编号，12 项已替代方案归入历史；维护者的历史已测与访客自己的结果分开保存。
- 验证：105 项针对自动测试、实际 Blender GUI 操作与撤销、试用包重新解压启动、12 项本地浏览器检查和 6 项线上验收通过。
- 待人工测试：MB-40（组件子菜单和紧凑栏）、MB-41（公开下载、试用与反馈）。其余未测项沿用[测试清单](compatibility/2026-09-14-manual-test-ledger.md)，自动化结果不替代人工结果。
- 对应提交：建模与试用包 `7246459183c4`；公开门户 `b2fa955d24e7`。

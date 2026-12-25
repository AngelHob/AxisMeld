# AxisMeld 开发接续

## 2026-12-25 · 当前开发与发布方式

先读 [AI 开发与 GitHub 反馈](docs/development/2026-12-25-github-feedback.md)。AI 完成实现和自动验证后打包发布，根据北京时间每天 09:00、18:30 收集的授权 GitHub 反馈逐项修复。未发生变化时不重复发包。下方历史批次要求维护手工测试页、更新编号和等待人工验收的条款已停止执行。保留历史结果，不再发布手工清单。下载页、版本号、GitHub 反馈表单、程序及发布附件需各自核对。

## 2026-12-18 · 原生外部引用

阅读[原生引用记录与复验](docs/development/2026-12-18-reference-protection.md)。测试只用自行生成的独立工程。不要执行 workspace.mel 或覆盖用户库。保留延迟加载，区分无引用和无法证实，检查显式回写与原样复制两条路径。来源标签的旧版导出过滤必须保持。沿用 BAR-12、PR-09。

## 2026-12-18 · 共享网格整组回写

先读[回写约束与复跑](docs/development/2026-12-18-instance-patch.md)。meshEdits 只用于 PATCH，由已绑定且全部参与的组产生，两端均要查原生所有者全集。不可从相同几何、名称、选中数量或 CREATE 的 meshInstances 推断。保留单节点变换与改名。沿用 BAR-12。

## 2026-12-18 · 保留原生网格实例

先读[原生实例和旧版过滤](docs/development/2026-12-18-mesh-instances.md)。只从真实数据关系继承网格实例。不能按几何、名称或同一底座推断。来源记录字段不能随意扩展，须验证上一版 FBX、glTF 对自定义属性的过滤。原生流程可按阶段复用原始记录。沿用 BAR-12、PR-09。

## 2026-12-18 · Max 命名选择集

阅读[原生索引和副本保护](docs/development/2026-12-18-max-named-sets.md)。只凭命名选择集的名称不能判断成员。保留空组和重名的原生行，区分无组目录与旧版没有目录的工程。操作前后都检查原件哈希，独立重开核对组及顺序。法线只在隔离私有进程批量读取，逐节点指定目标，禁止回写临时修改器。沿用 BAR-12、PR-09 的编号与人工结果。

## 2026-12-18 · Isolation

读[多切割经过已保存组件](docs/development/2026-12-18-cut-members.md)。折点零向量仅限已验证原图、端点插值及父层的内部链。不得全局放宽解码或重写旧文件。人工沿用 MB-21。旧窗口故障可以只重开测试副本，宿主记录可离线比对。

见[双视窗交互](docs/development/2026-12-18-isolate-interaction.md)和[新对象边界](docs/development/2026-12-18-isolate-new-objects.md)。勾选仅属于当前会话。切换加载新对象不清空已有勾选。选择跟随会改变显示，有更高优先级。严禁按全场景 UID 差集识别新建。复制后等待父子重映射和母宏提交。

按[独立显示与 Maya 原生副本验收](docs/compatibility/2026-12-18-isolation-acceptance.md)复跑。独立显示的视窗开关、场景对象组、相机书签与快速选择集分别处理。Maya 副本回写保留标准面板和时间线数据，禁止执行场景脚本或替用户接受安全校验。旧来源、同名冲突、标签被换、缺员和多批次按完整集合判断。先核对已有结果，图形与 Maya 进程串行，BAR-10 和 BAR-12 保留原编号及人工状态。

## 2026-12-17 · Relations

先读[集合与独立显示验收](docs/compatibility/2026-12-17-relations-acceptance.md)。组件目录归对象，最近一次合并方向要与实际 Mesh 的凭据匹配。跨撤销只保留会话标识和名称，不能跨多个中间快照保留指针。独立显示的成员从当前视层求值结果读取，写入前后均须核对实际面板。Maya 快速集按 UUID 和成员证明回写，原件只读。保持 MB-21、PR-04、BAR-10 和 BAR-12 及手工记录。按[改动分配验证](docs/development/2026-12-17-focused-checks.md)，每个相同用例只有一位执行者。

## 2026-12-17 · Groups

先读[集合与热盒验收](docs/compatibility/2026-12-17-groups-acceptance.md)。集操作共用 set_management 和 set_membership。跨操作不得缓存 BMesh、元素或 RNA 指针。旧文件读写、同名替身、多副本、来源不足、隐藏、原生撤销及用户活动属性都要覆盖。识别用户字段时不能只看前缀。修改侧栏请跑 editor_remove 的 --focus 和 --rapid --focus 两种真实窗口序列，分别验证光标悬停与按住期间的换行。保持 MB-21、PR-04 及手工历史。

## 2026-12-17 · Sets

按[组件选择集验收](docs/compatibility/2026-12-17-sets-acceptance.md)复跑。公共操作放在 set_management，菜单保留对象、编辑网格、姿态三种分派。保持目录与编辑网格撤销同步。追踪版本、数据前缀和 glTF 的系统属性过滤需同时核对。勿按旧索引猜选，不得清除仍被共享副本引用的层。

## 2026-12-17 · Panels

按[面板与动画验收](docs/compatibility/2026-12-17-panels-acceptance.md)复跑。默认骨骼工具只在事件实际匹配时适配，不能把临时参数写回预设键表。保持旧版禁用、改键和插件同名项的升级测试。快速选择集只使用本地可写对象，书签沿用原生时间标记名称，禁止把区间写进标记的自定义属性。发布前核对隔离安装、旧版升级与非目标编辑器。

## 2026-12-17 · Workflow

先读[工作流验收](docs/compatibility/2026-12-17-workflow-acceptance.md)，按模块运行对应的脚本。交互层使用 Blender 原生命令、RNA 和编辑器状态，禁止在菜单、热盒或时间轴另建一套几何、动画求值、渲染或撤销实现。保留 Blender 兼容界面。视窗书签归场景，过滤预设归用户，新增抬头读数及通道选择归当前会话。普通 Python 检查与真实窗口证据分别记录。

## 2026-12-17 · Direct

先读[原生场景直传与回写](docs/development/2026-12-17-direct-scenes.md)。Max 现已恢复，三种格式的 FBX 备用都须显式选择。用独立工程和隔离配置串行测试，分别验证不变副本与只改选中项。不能把回写误作覆盖原件，也不能用模拟检查替代授权宿主重开。视窗测试见[底部反馈](docs/development/2026-12-17-viewport-feedback.md)、[单列工具箱](docs/development/2026-12-17-single-toolbox.md)与[抬头显示](docs/development/2026-12-17-hud.md)。

## 2026-12-17 · Studio

先读[工作流与复测](docs/compatibility/2026-12-17-studio-acceptance.md)。热盒把绘制、命中和退回作为同一路径验证。多切割使用同一查询做悬停和第一次点击，改动后需重复检查同拓扑几何更新、撤销、跨编辑器和原生键位。安装测试仅用 verify.py 分配的隔离键和新目录，保留已有安装和用户工程。

首次加入请先读[贡献者指南](CONTRIBUTING.md)和[当前路线图](docs/ROADMAP.md)。运行 `python -B tools/axismeld/quickcheck.py` 可在没有 Blender 和 Maya 的机器上检查独立模块。原生修改仍需对应安装件和窗口测试。下文各批的版本号、统计和通过结果只适用于当时的提交。

## 2026-12-16 · Endurance

[功能提交](https://github.com/AngelHob/AxisMeld/commit/0968ef00910328104e7e12048e3dc7d6b935a796) · [下载与核验](docs/compatibility/2026-12-16-endurance-acceptance.md) · [复跑命令](CONTRIBUTING.md#endurance)

先读[连续按键与热盒失焦](docs/development/2026-12-16-queued-tools.md)。改动事件处理时同步检查 TS-08 的两键松开顺序、RET-23 的快速套索与 RD-04 的失焦。保留输入框、面板拖动、用户改键和插件处理器的优先级。

按[连续编辑](docs/development/2026-12-16-tool-endurance.md)复测 PR-06，分开记录单进程实际时长、短测、撤销与副本重开结果。按[多浮窗切换](docs/development/2026-12-16-workspace-identity.md)复测 RET-11，检查每扇浮窗的位置与实际内容。屏幕身份只在本次工程运行期间使用，不写进个人布局。自动回放沿用独立配置，人工状态由测试者确认。

## 2026-12-16 · Interaction

[功能提交](https://github.com/AngelHob/AxisMeld/commit/67ead6efccade7165492116343e9f96ccf694eba) · [下载与核验](docs/compatibility/2026-12-16-interaction-acceptance.md) · [复跑命令](CONTRIBUTING.md#interaction)

先对照[底栏帮助](docs/development/2026-12-16-status-help.md)、[套索](docs/development/2026-12-16-tool-qa.md)、[工具架](docs/development/2026-12-16-shelf-qa.md)和[工作区](docs/development/2026-12-16-workspace-stability.md)。RET-18 保留模态反馈、报告、用户指定状态和原生兼容界面。RET-23 只调整 3D 视窗中套索与备用套索的默认拖动修饰键，保留用户改绑、手柄及其他编辑器。

按[打开工程后的原生报告](docs/development/2026-12-16-open-reports.md)核对默认工作区切换、兼容模式和关闭“加载界面”。只在原窗口切换完成后显示待处理报告，保留信息记录。不要自动重连缺失链接或改写用户工程。

BAR-05 验证两个进程共享临时工具架，冲突时先重载。RET-10、RET-25 复测同一布局重复恢复、不同布局保留和带点名称。核对旧入口、原生回退和撤销，再在工程副本与实体设备上记录未覆盖的操作。自动回放不更新人工勾选。以下为历史批次。

## 2026-12-16 · 同组页签拖回侧栏

同组拖回只回收非活动的独立分类页，保留当前视图和其他页签。回归入口为 `tests/python/axismeld_sidebar_return.py`，用中英文检查 8 个场景、取消和实际绘制。

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-redock-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/2fbf6ec9b1e864d97ce8e19d8532704833a8891f) · [设计](docs/development/2026-12-16-redock.md) · [验证记录](docs/compatibility/2026-12-16-redock-acceptance.md)

## 2026-12-16 · 崩溃报告、工具拖选与浮窗回收

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-crash-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/0f6f3daeeaa97ae9e1a2f46a954d9d8508239a70) · [验收记录](docs/compatibility/2026-12-16-crash-acceptance.md)

先读[崩溃报告](docs/development/2026-12-16-crash.md)、[工具拖选](docs/development/2026-12-16-tool-select.md)、[拖回侧栏](docs/development/2026-12-16-redock.md)、[工作区菜单](docs/development/2026-12-16-workspace-popup.md)和[安装器](docs/development/2026-12-16-installer.md)。Windows 崩溃报告默认只在本机生成。自动化仅使用独立配置与模拟接收端，不能向用户账号或公共仓库提交测试报告。测试复现步骤时只核对操作顺序，不执行日志。

回归 RET-22 至 RET-25 时保留旧设置、用户改键、原生兼容入口、个人工作区和原有工具。按 M3 验证底部反馈，按 M4 复测常用键位与手柄，按 M5 在实际设备验证保存、恢复、工程往返和独立安装。检查安装器和 ZIP 来自同一提交，逐项核对四份发布资产。以下为历史批次。

## 2026-12-16 · Cycles 界面同步渲染修复

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-render-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/75eb178131d6c040aa048f6e5a7a12ec629700d1) · [验收记录](docs/compatibility/2026-12-16-render-acceptance.md)

先读[渲染上下文设计](docs/development/2026-12-16-render-context.md)。RET-21 在有界面的 Windows 上检查 Cycles 同步调用、渲染后重绘、异步调用、取消和再次渲染。保留 `bpy.ops.render.render()` 的同步完成语义，继续使用原生上下文销毁和断言。构建要重新编译 `source/blender/render/intern/engine.cc`，检查 `bf_render` 和最终 Release 程序，并验证完整安装。

继续按 M3 核对命令与反馈，按 M4 检查输入和中文，按 M5 验证实际设备、驱动及工程副本。保留已有功能、个人工作区及 Blender 兼容入口。以下为历史批次。

## 2026-12-16 · 层编辑器与集合归属

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-layers-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/3e40d2bfcd16f01c11acb76bf2ad471ca7b52125) · [验收记录](docs/compatibility/2026-12-16-layers-acceptance.md)

先读[层编辑器的成员选择](docs/development/2026-12-16-layer-members.md)和[修改集合归属](docs/development/2026-12-16-layer-edit.md)。RET-19 使用集合名称左侧图标，只改当前视图层中的选择和活动项。RET-20 使用眼睛左侧的集合菜单，直接修改 Blender 集合。按用户决定保留多集合归属，注意共享场景和渲染影响。复测最后一条场景路径、撤销重做、保存重开及不可写目标。

接续 M3 底部命令和操作反馈、M4 输入和中文核对、M5 工程与设备验证。保留已有命令、个人工作区和原生兼容入口。以下为历史批次。

## 2026-12-16 · 侧栏焦点与底部命令搜索

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-focus-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/64f244625140654961b6e723c3f6aa757fa8201a) · [验收记录](docs/compatibility/2026-12-16-focus-acceptance.md)

M4 的 RET-17 对照[侧栏焦点设计](docs/development/2026-12-16-sidebar-focus.md)与[独立窗口测试](docs/BUILD_AND_DELIVERY.md)。只在 Maya 界面的通道盒、属性编辑器和建模工具包使用当前视图已启用的工具、切页和重做键位。文本框、弹窗、拖动、用户改绑与插件优先。无需为其他编辑器添加全局键位。曲线和晶格编辑时保留主视图的 Ctrl+A 全选，侧栏不新增全选。

RET-18 对照[底部命令搜索设计](docs/development/2026-12-16-status-search.md)。点底部搜索时沿用同窗可见的 3D 视图，无 3D 视图时退回原生状态栏搜索。保留 Python 控制台、信息窗口和原生状态帮助。

接续 M4 输入、焦点和中文核对，保留 M3 层编辑器和底部反馈的后续工作，按 M5 验证工程恢复、第三方插件和实体设备。保留个人配置、历史功能和原生兼容入口。以下为历史批次。

## 2026-12-16 · 通道盒、工具箱与时间轴

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-channels-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/a489c05cf961249191f74fd3a8288b0cfc5c9d88) · [验收记录](docs/compatibility/2026-12-16-channels-acceptance.md)

先读[改动前的 Maya 与 AxisMeld 对照](docs/compatibility/2026-12-16-channel-input.md)和[通道盒输入设计](docs/development/2026-12-16-channel-input.md)。RET-14 只改变对象模式通道盒的变换数值录入。直接输入给可编辑的选中项赋相同绝对值，Alt＋单击只改活动项。保留增量拖动、仅确认时按 Alt、原生侧栏和属性编辑器的行为。复测浏览、撤销、锁定的活动轴和自动关键帧。

RET-15 检查[双击工具设置和最近工具](docs/development/2026-12-16-toolbox.md)，按窗口、工作区和模式区分最近项。RET-16 检查[逐帧与按步长跳转](docs/development/2026-12-16-frame-step.md)，保留原生时间轴和旧键位。

接续 M3 层编辑器与底部命令和反馈，随后处理 M4 输入一致性和 M5 生产验收。保留旧入口、个人布局和原生兼容路径，见[窗口测试](docs/BUILD_AND_DELIVERY.md)。以下为历史批次。

## 2026-12-16 · 个人工作区、专业预设与属性页签

[Windows 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-workspaces-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/29c2b04857ef653143a3458b532afd9c4b821dc0) · [验收记录](docs/compatibility/2026-12-16-workspaces-acceptance.md)

先读[独立工作区](docs/development/2026-12-16-workspaces.md)。RET-09～12 分别覆盖[命名副本](docs/development/2026-12-16-workspace-storage.md)、启动与跨工程、[浮窗和页签](docs/development/2026-12-16-workspace-windows.md)、[七套预设](docs/development/2026-12-16-workspace-presets.md)。RET-13 对照[属性页签](docs/development/2026-12-16-property-tabs.md)。运行[窗口回归](docs/BUILD_AND_DELIVERY.md)，另按普通启动验证重开与兼容偏好。

区分个人命名副本、最近布局和工程内工作区。自动保存不得覆盖命名副本，个人配置不得携带场景内容或执行脚本。兼容模式保留原生入口。F2～F6 只换菜单集，Ctrl+A 保留返回通道盒和层的路径。

接续 M3 通道盒与层、工具箱和底部控件，随后推进 M4 输入一致性、M5 生产验证。按[界面路线](docs/development/2026-12-15-maya-ui-roadmap.md)保留既有功能和用户数据。以下为历史批次。

## 2026-12-16 · 视口显示、停靠与工具架

[预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-continuity-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/commit/38778c0c8f4b0e2def5dca52dc0c58005c7edc2d) · [验收记录](docs/compatibility/2026-12-16-continuity-acceptance.md)

[显示与热盒](docs/development/2026-12-16-view-continuity.md)、[停靠恢复](docs/development/2026-12-16-dock-continuity.md)、[工具架整页管理](docs/development/2026-12-16-shelf-continuity.md)见 RET-06～08。下一轮对照 655 个命令、707 个工具架可用键、25 个菜单动作、24 个视图与编辑器入口和 46 个工具与创建键。保留显示菜单与热盒的同一来源视口和原生局部视图的独立语义。

公开 Windows 包只提供 `AxisMeld.exe` 入口。默认 Maya 布局与键位，原生兼容界面仅从“偏好设置 → 界面 → 显示”选择。旧文档中的手选键位和原生视图栏入口由此取代。保留所有功能与个人数据。见[启动](docs/development/2026-12-16-maya-startup.md)、[页签](docs/development/2026-12-16-dock-history.md)、[浮窗](docs/development/2026-12-16-viewport-retention.md)和[工具架](docs/development/2026-12-16-shelf-retention.md)。常规启动与重启采用 `tests/python/axismeld_interface_startup.py`，不能仅靠带工厂参数的窗口回放验收。

## 2026-12-15 · Maya 视图栏、工具架与 Maya 场景交换

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-controls-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/tree/bc04af1835c0598fa3c8a70099240751b9a66642) · [验收记录](docs/compatibility/2026-12-15-controls-acceptance.md)

- 用户明确要求简化 UI 时必须保留全部已有功能。保留个人配置、稳定键、原生命令和扩展入口。每次改动核对旧入口去向与实际可访问性，禁止仅用数量相等代替检查。面板菜单可切回 Blender 原生视图栏，完整模式下从左上角 Blender 图标的“用户界面元素”切回。
- 工具、按钮、编辑器与专业配置见[模块分工](docs/development/2026-12-15-team-modules.md)、[按钮](docs/development/2026-12-15-bar-controls.md)、[视图栏](docs/development/2026-12-15-viewport-strip.md)。Ctrl+1 用于每视图独立显示，编辑网格时目前按物体隔离。保留原生点边面选择模板的 Ctrl 和 Shift 操作。
- [Maya 交换](docs/development/2026-12-15-scene-bridge.md)仅支持可信场景，使用本机授权 Maya 和 FBX，不承诺复杂场景无损往返。用户已要求 3ds Max 搁置。
- 本批 547 项验收，当前 530 项、历史 17 项，保留 47 项原有人工标记。BAR-01～BAR-12 待人工复核。

## 2026-12-15 · 选项卡停靠与紧凑顶栏

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-docking-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/tree/b323c31b516d0e251540f91c30c17d3d8542bfd3) · [验证记录](docs/compatibility/2026-12-15-docking-acceptance.md) · [顶栏实测](docs/compatibility/2026-12-15-docking-bars.md)

在 Maya 工作区，双点移动整组，选项卡移动单页。保留原生工作区、未分组编辑器历史、右侧分类和项目独立配置。顶栏由带工作区的主菜单、带固定面板按钮的状态行、含管理列与页签的工具架构成。隐藏选项卡仍可切换工具架。操作及边界见 [面板停靠](docs/development/2026-12-15-docking.md)、[顶栏](docs/development/2026-12-15-docking-bars.md)、[范围控件](docs/development/2026-12-15-maya-range.md)。

后续修改全局横栏时联测狭窄窗口、隐藏单层、独立滚动、左右固定区、切回普通工作区与标题栏中键拖入。改动停靠结构时联测同类多实例、编辑中禁止移动、取消、重开与跨窗回并。保留区分实体热插拔和模拟系统通知的记录。目录 535 项，当前 518 项，历史 17 项。人工记录 47 条，当前待测 473 项。DOCK-01～20 均保留待人工验证状态。

## 2026-12-15 · Maya 常规工作区与个人工具架

[Windows x64 生产验证预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-production-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/tree/fb6be61147fb80b1de4669021bd5d681009bd7ea) · [验收记录](docs/compatibility/2026-12-15-production-acceptance.md) · [操作说明](docs/development/2026-12-15-maya-general.md)

使用 Maya 键位后点工作区栏 Maya。保留原生工作区、模式菜单、24 个原生编辑器入口和完整原生工具。窗口另开、面板原位切换；工具架支持中键拖放、Ctrl+Shift 菜单添加及独立个人配置。按 [UI 路线](docs/development/2026-12-15-maya-ui-roadmap.md)继续完善任意停靠和页签组、范围滑块与个人工具架。新 Windows 环境按 [独立构建说明](docs/development/2026-12-15-reproducible-windows.md)验证。

目录 515 项，当前 498 项，历史 17 项。保留 47 条人工记录，当前待测 453 项，含 PR-01～11。实机与模拟输入、独立回读与真正第二台电脑测试分开记录。部分 UI 测试窗口可能切到前台。

## 2026-12-15 · 工具栏、热盒和菜单切换

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-unified-tools-preview) · [验收记录](docs/compatibility/2026-12-15-unified-tools-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-unified-tools-preview-snapshot.json)

- 本批[交互约定](docs/development/2026-12-15-unified-tools.md)和[Maya 对照](docs/compatibility/2026-12-15-unified-tools-maya.md)优先。按钮松开或菜单选中时才提交。打开、关闭、灰项和移出取消保留旧预览。多切割已落段按普通右键提交，工具仍激活。单起点不拆边。
- [原生菜单及简中](docs/development/2026-12-15-unified-ui.md)与[输入](docs/development/2026-12-15-unified-input.md)同步。保留原生入口、插件实际优先级和人工记录。
- 目录 504 项，当前 487 项，历史 17 项。47 项已有人工标记，当前 45 项。当前待测 442 项，全表待测 457 项。UT-01～15 保持待测。

## 2026-12-15 · 操纵器拖动与工具键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-drag-keys-preview) · [验收记录](docs/compatibility/2026-12-15-drag-keys-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-drag-keys-preview-snapshot.json)

- 最新规则见[操纵器拖动与工具键](docs/development/2026-12-15-drag-keys.md)。左键或中键按下并持续控制变换时，点按工具键不中断拖动，松手后不补切。先松手再切换。键盘与菜单启动的预览沿用先确认再切换。不能仅凭最近的鼠标按钮类型或松开确认偏好判断。
- 多切割有有效切线才写入撤销。单起点不做拆边，空闲回车保留重命名。拖动时机以本版为准，前一版的即时交接记录只作历史对照。
- 目录 489 项，当前 472 项，历史 17 项。人工标记 47 项，当前 45 项。当前待测 427 项，全表待测 442 项。新增 DK-01～06 保持待测。

## 2026-12-15 · 确认编辑与切换工具

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-handoff-preview) · [验收记录](docs/compatibility/2026-12-15-tool-handoff-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-tool-handoff-preview-snapshot.json)

- 按[窗口管理器交接规则](docs/development/2026-12-15-tool-handoff.md)维护工具切换。按当前的真实快捷键确认旧操作并启动目标。保留空预览、专用输入、原生确认与撤销，不向整个窗口补发 Enter。
- [Maya 2026.2 实测](docs/compatibility/2026-12-15-maya-tool-comparison.md)区分松开鼠标与拖动中点按。当前按新工具键立即接手，Maya 拖动中会忽略点按。单点拆边涉及几何行为，保留现有算法与 Blender 原生入口。
- 测试目录 483 项，当前 466 项，历史 17 项。已有人工标记 47 项，当前 45 项。当前待测 421 项，全表待测 436 项。本批新增 TH-01～08。

## 2026-12-15 · 工具切换与 Maya 中文术语

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-switch-preview) · [验收记录](docs/compatibility/2026-12-15-tool-switch-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-tool-switch-preview-snapshot.json)

- 快捷键切换工具时要统一考虑编辑确认、空操作退出、取消、撤销与持续按键。参见[工具切换](docs/development/2026-12-15-tool-switch.md)。按实际生效的键图和上下文处理。用户举的多切割是示例，其他操作也按同样的原则逐项核对。只在明确接入的原生操作中处理，避免全局补发 Enter。
- 简中工具和菜单优先按 [Maya 2026.2 词条](docs/development/2026-12-15-maya-terms.md)核对。保留 Blender 原生菜单、翻译、数据名和其他语言。保留子对象仍为灰项。
- 公开目录 475 项，当前 458 项，历史 17 项。人工已测标记 47 项，当前 45 项。当前待测 413 项，全表待测 428 项。本批新增 TK-01～12，自动化没有替用户勾选。

## 2026-12-15 · 视窗最大化与专注模式

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-panel-display-preview) · [验收记录](docs/compatibility/2026-12-15-panel-display-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-panel-display-preview-snapshot.json)

当前按[视窗显示设计](docs/development/2026-12-15-panel-display.md)、[试用指南](docs/development/2026-12-15-windows-pilot.md)和本版验收接续。Shift＋空格最大化、Ctrl＋空格专注。保留四模式属性与通道键位。旧记录按相应版本查阅。

## 2026-12-15 · Ctrl＋A 与属性、通道入口

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-attribute-channel-preview) · [验收记录](docs/compatibility/2026-12-15-attribute-channel-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-attribute-channel-preview-snapshot.json)

当前按[属性与通道设计](docs/development/2026-12-15-attribute-channel.md)与本版验收接续。四模式 Ctrl＋A 切换属性和通道，Ctrl＋Shift＋A 全选。下方记录中 Ctrl＋A 全选的描述属于旧版本。

## 2026-12-15 · F2～F6 与标题栏滚动

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-menu-sets-preview) · [验收记录](docs/compatibility/2026-12-15-menu-sets-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-menu-sets-preview-snapshot.json)

本版含前几批热盒、工具侧栏与视窗菜单调整。以本版验收和[菜单集设计](docs/development/2026-12-15-menu-sets.md)为准。用户保留所有平铺菜单，使用原生横向滚动。下方为历史交付记录。

## 2026-12-15 · 右侧工具面板与空白右键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-empty-rmb-preview) · [验收记录](docs/compatibility/2026-12-15-empty-rmb-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-empty-rmb-preview-snapshot.json)

本版包含同日 Q 四向和径向停留修复。请按最新验收记录区分当前行为和历史结论。下面的旧交付按日期保留。

## 2026-10-29 · 自定义属性参数窗口交付

**当前交付：自定义属性参数窗口修复预览。** 版本 `axismeld-2026.10.29-custom-property-preview`；[下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.29-custom-property-preview)。 [本批验收](docs/compatibility/2026-10-29-custom-property-acceptance.md) · [集中指纹与验证快照](docs/compatibility/2026-10-29-custom-property-preview-snapshot.json)。

继续以 UI、交互和 Maya 2026 默认快捷键为优先；新增建模、Skin/Skeleton、UV 算法保持暂停。 CP-01～CP-05 与原 PN-01～PN-06 继续待人工；物理鼠标操作、物理 F3 搜索、双语和高 DPI 可读性及完整视觉布局仍待人工验收。

下方既有日期记录保留为历史；当前版本以上段和本批快照为准。

## 2026-10-29 · 属性导航交付

**当前交付（2026-10-29）：Transform / Modifiers 属性导航预览已发布并核验。** 在现有界面中打开 Blender 原生变换与修改器属性，保留中英文显示、18px 伴随列表与现有交互；不增加建模算法。 [下载完整预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.29-property-navigation-preview)；功能/native 源码 `45a5a51a01925164f11dcf4ce1ecbb8be217dced`，固定 Blender 5.4 Alpha upstream `754ebe3c4b4e1402a159df6e1e58823cc93ef887`。

10 组 127 项针对性 Python、当前真实事件 hotbox-repost、最终安装和独立解压副本各 14 项 GUI、本地网站 14 项浏览器检查通过。完整包 6,533 文件、154 选定资源，stage/extract、匿名下载和公开包工厂启动通过。ZIP 280,173,712 字节，SHA256 `88c3a3728bed8f3d83fd6229545a06493c071ffc4e458b27c482cff048027858`；EXE SHA256 `e85cc631490981c0a4893ffd6fe60b4bc70c2534108c21c181219c86772a74a4`。本批为 Python 改动且 buildinfo OFF，EXE hash 与双语基线相同；如实记录，不称独立可复现重编证明。

公开目录 400 项（当前 386、历史 14），47 项仅为历史已测；当前初始待测 339、全表初始待测 353。本批新增 PN-01～PN-06，六项均待人工；既有编号与人工结果保留。

实际 GUI 验证覆盖原生 RNA 属性与 operator/Undo：最终安装候选 14 项、独立解压运行副本 14 项通过；物理 F3 键盘搜索和字段鼠标编辑未自动化，仍待人工。启动截图存在覆盖视窗的启动模态框，不能据此宣称全部视觉布局已验清。

继续 UI、交互与 Maya 2026 默认快捷键优先；新增建模、Skin/Skeleton、UV 算法暂停。后续可按用户反馈改进既有 Options 体验，不自动开启新算法开发。

公开 Pages 本批六资源已逐字节核验通过，提交 `22f6ad60ddac2261e44ac26e64540dc8b390f74b`；最终网站配置下 14 项浏览器检查通过。 详见[本批验收](docs/compatibility/2026-10-29-property-navigation-acceptance.md)与[发布快照](docs/compatibility/2026-10-29-property-navigation-preview-snapshot.json)。

当前人工维护且按入口分组的 tools/testing_site/catalog.json 是公开目录权威来源。不要运行旧 tools/utils/axismeld_public_test_catalog.py 导出：它遗漏多段 BI 编号和新组，会把当前目录回退；同步维护人工 ledger 与按入口索引。

以下原日期记录保留历史证据；当前交付与计数以上段及本批快照为准。

**最新交付（2026-10-13）：双语界面完整预览已发布并核验。** 标签保留 `axismeld-2026.10.12-bilingual-ui-preview`；仅 `en_US`/`zh_HANS`，默认英文。原生词库与补词覆盖热盒、菜单、Options、灰说明和内置 Rigify，测量与显示同文；真实数据名称、18px 列表、Views 间隔及既有交互保持。旧 locale 回退/保留、中文保存重启及重载工厂启动布局保留已保存 prefs 已验证，不能称作重置全部偏好仍保留中文。见[双语验收](docs/compatibility/2026-10-13-bilingual-ui-acceptance.md)。

本批已通过新构建/安装（6,529 文件、153 选定资源）、2 组 114 原生、7 组 90 Python、3,737 固定源词运行时、129 原生按钮/英文往返、5 旧偏好种子/7 新进程、既有 3 套交互、最终双语 GUI 52 记录、中英文说明与 18/27px 几何、本地网站 14 浏览器检查。完整[双语预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.12-bilingual-ui-preview)已公开发布；功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，运行 EXE 与本批验证相同。6,532 个发行文件、153 项选定资源、独立解压/工厂启动、匿名下载和公开包 3,737 源词运行时已核验。Pages `af31ae30e55c79781b3ff42e8d811d2f71ca7725` 的六个公开资源逐字节一致。 另有88项实际Views净间隔比较通过；见[发布快照](docs/compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)。49项BI仍待人工；不自动恢复新算法。

**上一已核验交付（2026-10-11 18px companion preview）：热盒下方列表 18 像素预览已发布。** 仅将热盒下方伴随列表及其级联普通行高设为 18 逻辑像素（100% 界面缩放），Options 宽 18、细分隔 4.5；文字、图标、列宽和留白沿 18/24 的局部比例同步，高 DPI 保持 Blender 界面缩放规则；周围方向按钮、四视图间隔、主热盒栏及普通原生菜单保持原尺寸。完整条目、底部避让和说明无空间时隐藏的规则保持，不折叠、不滚动，不随窗口继续缩小。 沿用 Blender 5.4 Alpha 固定上游 `754ebe3c4b4e1402a159df6e1e58823cc93ef887`，本批未再次合并上游。6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过。[下载新版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-18px-companion-preview)，源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`；匿名下载、干净解压及工厂启动已核验。详见[本批验收](docs/compatibility/2026-10-11-18px-companion-acceptance.md)与[发布快照](docs/compatibility/2026-10-11-18px-companion-preview-snapshot.json)。本批 Pages `b448822d223e` 的 6 个公开资源逐字节核验通过。公开目录 345 项（当前 331、历史 14），47 项仅历史已测，当前初始未测 284、全表初始未测 298；最新标记 GU-28。既有编号与人工结果保持，自动化不替用户勾选。新增建模、Skin/Skeleton、UV 算法继续暂停。

- 新接手先读 `docs/ROADMAP.md`、`docs/CURRENT_ISSUES.md`、`docs/HANDOFF.md`，再读当前模块设计与源码。旧日期文档是历史设计，不可据其状态重做已经交付的功能。
- 当前开发分支为 `axismeld/phase-2a`；默认 `axismeld/integration` 未包含最新功能。不要自动合并到默认分支；新机拉取、LFS、构建、验证及发布说明见 `docs/BUILD_AND_DELIVERY.md`。
- 保留 Blender 全局菜单与工作区栏。Modeling 七根菜单保持；Vertex/Edge/Face 在 Edit Mesh 内；不恢复 Deform/Generate 根。Rigging 是原生工作区，Rigify 是内置模块。
- 双语改动先读 `docs/development/2026-10-12-bilingual-ui.md`。保留英文源目录/稳定 ID，只在显示边界翻译；IFACE/TIP 与 Menu/Operator 上下文、测宽和绘制必须一致。内置工作区只翻译标签，不改实际名称；旧“建模”兼容保留，其他用户数据/路径不译。默认 Blender 键位、Layout 和英文不变。
- Maya 未适配功能保留灰占位，Options 与正文独立；使用真实原生 Menu/operator 上下文，不把相似功能冒充等价，不隐式修改选区来绕过不可用条件。
- `AXM-COMPAT-001` 全局缩放差异按用户决定搁置，不自动重启。人工验收暂缓不阻止可验证的开发，但自动化不得替代人工状态。
- 当前优先级（2026-09-29 用户更正）：UI、交互与 Maya 2026 默认快捷键优先，暂停新增建模、Skin/Skeleton、UV 算法和功能适配。U0–U3 当前范围实现已完成；保留已实现入口和回归，接续先查本批验收与具体反馈，不重复开发。阶段交付后报告范围与待人工内容，由用户决定何时恢复功能开发；不自动回到 A2 Influences。
- Space → File 只接入 Open Scene / Save Scene As 两个无默认快捷键的语义命令。跨窗松键依靠精确调用 token 穿过原生确认链；不得改成全局键盘拦截、跳过确认或把其他 File/Window 灰项批量启用。设计见 `docs/development/2026-10-11-file-window-release-design.md`。
- 公开目录为 394 项（当前 380、历史 14），保留 47 项历史已测标记；当前初始未测 333、全表初始未测 347。本批新增 49 项 BI 验收，新增标记共 50 项（含保留 GU-28）。既有编号与人工结果保持，自动化不替用户勾选。 本地网站14项检查和Pages六资源逐字节核验通过，本批下载入口已更新。

## AxisMeld 热盒约束

- 修改或新增方向热盒前，阅读 `docs/development/2026-09-14-hotbox-reference-contract.md`。
- 四视图控制的二级热盒是布局与操作标杆。五行热盒第2/4行及第3行的横向净间隔须与它直接比较；不得只复用公式却留下更窄的中心宽度，不得缩小四视图或牺牲间隔来让测试通过。
- 同时验证实际按钮、中心取消区域、缺席方向与外延命中。既有“短划能命中”测试不能覆盖用户报告的误触问题。
- 方向动作使用热盒；设置、选项列表和深目录使用原生普通菜单。保留按键释放、取消、父子返回及QWER持键反复唤出的规则。

## 开发完成流程

- 用户已明确授权：每次 AxisMeld 开发完成并验证后，都要提交并推送到 GitHub，不再逐次询问。
- 同一批改动更新 `docs/CHANGELOG.md`，记录日期、关联反馈、功能或修复、验证结果和未覆盖范围；提交日志不能代替修改日志。
- 发布试用包时标明对应源码版本，更新下载页、项目说明与 GitHub 反馈入口。验证以针对性自动回归和实际反馈为准。
- 从 2026-12-21 开始，每次发行 AxisMeld 试用版都要递增版本号。核对程序内版本、试用包、版本清单和安装后卸载信息，不能用同一版号替换另一批试用成品。
- 每个试用版本打包并通过必要检查后，立即发布 GitHub 试用版，核对公开附件并更新下载页和首页链接。北京时间 09:00、18:30 是反馈检查时间，不限制发布时间。
- 每次新版本发布并核对公开附件后，自动原位升级本机登记的 AxisMeld，只保留最新版。程序使用中不强制退出，在下一轮检查时重试未完成的升级，即使本轮没有新反馈。更新后先核对启动、快捷方式、卸载登记和用户数据，再清理可确认归属的旧程序及旧发行包。保留用户工程、偏好、插件、源码、构建依赖、验收记录和 GitHub 历史版本。
- 结束前确认 GitHub 远端已收到提交；未能推送或发布时明确报告原因，不将本地完成当作远端已更新。用户明确要求仅本地处理时，以当次要求为准。

# 新机器接续开发

## 2026-12-25 · 0.1.10

按 [GitHub 反馈流程](development/2026-12-25-github-feedback.md) 接续开发。当前下载页不再提供手动验收。参见 [UV 壳修复和命令](development/2026-12-25-api-uv-shell.md) 与 [Windows 验证](compatibility/2026-12-25-0.1.10-windows.md)。下方各条对应历史版本。

## 2026-12-22 · 0.1.2 公开试用

先读[程序与安装包验收](compatibility/2026-12-22-0.1.2-windows.md)、[大纲与 Common 整合](development/2026-12-22-common-integration.md)和[原位升级](development/2026-12-22-portable-upgrade.md)。功能提交 `9d551f59286` 已接入，不再应用旧版测试补丁。原生界面使用重编后的事件与绘制模块。Common 的集合显隐和成员操作需回到来源视口，不能在 Properties 以过时的集合索引执行。

试用包由程序 `1c3639f2b3e` 与安装维护器 `105a23c1013` 组成。首轮未登记的 0.1.1 便携版升级被拒，修复后两种升级均通过。版本清单与安装器分别记载来源。旧版用户编辑的脚本仍需保护。[GitHub 下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-0.1.2-preview)与[测试页](https://angelhob.github.io/AxisMeld/)对应同一批 0.1.2 成品。人工结果未变。

## 2026-12-21 · 0.1.2 开发候选

先读[复查范围及结果](compatibility/2026-12-21-0.1.2-review.md)、[变换手柄复现步骤](development/2026-12-21-transform-modal.md)和[可选曲面工具](development/2026-12-21-nurbs-proto.md)。变换中先区分手柄、键盘和专用滑移，再对照真实模态键图。手工记录和成品验收分开维护。0.1.1 至 0.1.2 的接口报告需要另对照[明确移除的雕刻入口](development/2026-12-21-retire-maya-sculpt.md)。

## 2026-12-21 · Windows RC6

交付版本的[运行源码](https://github.com/AngelHob/AxisMeld/commit/41e803d8ea437aeacfad471e60fef10c05fe89a6)与测试说明分开提交。先读[整包结果、内存观察和接续命令](compatibility/2026-12-20-windows-rc.md)、[逐项来源](compatibility/2026-12-21-rc6-workflows.json)和[旧版升级说明](compatibility/2026-12-21-selection-upgrade.md)。主界面与建模的本轮可执行清单已通过。新工作按实际变化补验，图形压力串行，保留过去失败与人工记录。真实生产项目请先备份 UV 接缝。下方是各历史版本当时的状态。

## 2026-12-20 · 当前交互开发线

从[操作与实现索引](development/2026-12-20-interaction-map.md)进入。当前按主页面、键位与热盒、建模的顺序补齐功能。先改设计和代码，待验边界写到[逐项记录](development/2026-12-19-interaction-worklist.md)。已有的窗口回放、编译、安装与整包流程留待相应阶段，下方按日期保留当时的操作和证据。

## 2026-12-18 · 从默认 Maya 界面继续工作

**[贡献者指南](../CONTRIBUTING.md)** 提供克隆、独立检查、源码与测试对照、个人分支和提交步骤。无需原开发者的聊天、私人配置或旧安装目录。先读[开发顺序](ROADMAP.md)选一个任务，再核对[限制](CURRENT_ISSUES.md)与[专业分工](development/2026-12-15-team-modules.md)。

| 要做什么 | 从哪里开始 |
| --- | --- |
| 修改现有实现 | 从团队约定的开发提交新建个人分支，确认当前处于开发或验收阶段。合并请求的目标选 `axismeld/phase-2a` |
| 复现公开预览 | [本轮源码与 SHA-256](compatibility/2026-12-18-selection-acceptance.md)对应 [axismeld-2026.12.18-selection-preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-selection-preview)，绑定 `1842dd792f393fab45f0528762fa4c67974da763`。后续文档提交不改变包身份 |
| 还原旧行为 | [试用步骤](development/2026-12-15-windows-pilot.md)和[键位表](compatibility/current-input-audit.md)。从“偏好设置 → 界面 → 显示”切换兼容界面，核对原生设置与扩展 |
| 验证改动 | [Windows 依赖](BUILD_AND_DELIVERY.md#dependencies)、[干净构建](development/2026-12-15-reproducible-windows.md)、[验收目录](compatibility/2026-10-12-tests-by-entry.md) |
| 汇报与交接 | 记录实际基线 SHA、任务 ID、改动文件、测试命令、通过与失败、未测范围和下一步。复现材料只使用可共享的脱敏样例 |

**优先接手**　沿[界面路线](development/2026-12-15-maya-ui-roadmap.md)继续 M4 输入与中文核对，兼顾 M3 层编辑器和底部反馈，按 M5 执行生产验证。既有功能和用户数据全部保留。对照[上版验收](compatibility/2026-12-16-render-acceptance.md)的 [75eb178131d6c040aa048f6e5a7a12ec629700d1](https://github.com/AngelHob/AxisMeld/commit/75eb178131d6c040aa048f6e5a7a12ec629700d1) 和 [Render 下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-render-preview) 验证交互和安装。保留用户隐私边界，自动化禁止真实提交。对照[Layers 验收](compatibility/2026-12-16-layers-acceptance.md)的 [3e40d2bfcd16f01c11acb76bf2ad471ca7b52125](https://github.com/AngelHob/AxisMeld/commit/3e40d2bfcd16f01c11acb76bf2ad471ca7b52125) 与 [Layers 下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-layers-preview) 检查原生上下文恢复，旧版复现只在隔离窗口和临时样件中进行。对照[侧栏验收](compatibility/2026-12-16-focus-acceptance.md)的 [64f244625140654961b6e723c3f6aa757fa8201a](https://github.com/AngelHob/AxisMeld/commit/64f244625140654961b6e723c3f6aa757fa8201a) 与 [Focus 下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-focus-preview) 检查层编辑器新增入口和原生兼容。对照[通道盒验收](compatibility/2026-12-16-channels-acceptance.md)的 [a489c05cf961249191f74fd3a8288b0cfc5c9d88](https://github.com/AngelHob/AxisMeld/commit/a489c05cf961249191f74fd3a8288b0cfc5c9d88) 与 [Channels 下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-channels-preview) 检查侧栏键位。对照[工作区验收](compatibility/2026-12-16-workspaces-acceptance.md)的 [29c2b04857ef653143a3458b532afd9c4b821dc0](https://github.com/AngelHob/AxisMeld/commit/29c2b04857ef653143a3458b532afd9c4b821dc0) 与 [Workspaces 下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-workspaces-preview) 检查入口和原交互。对照[更早的视口验收](compatibility/2026-12-16-continuity-acceptance.md)的 `38778c0c8f4b0e2def5dca52dc0c58005c7edc2d` 检查旧入口。

| 本批核对项 | 设计与操作 | 独立测试（位于 `tests/python/`） |
| --- | --- | --- |
| RET-09 | [命名副本](development/2026-12-16-workspace-storage.md)的另存、更新、改名、删除和重置 | `axismeld_workspace_config_test.py`、`axismeld_personal_workspaces.py` |
| RET-10 | [最近布局](development/2026-12-16-workspaces.md)、跨工程、损坏保护和兼容偏好 | `axismeld_workspace_roundtrip.py`、`axismeld_interface_startup.py` |
| RET-11 | [浮窗、停靠与页签](development/2026-12-16-workspace-windows.md) | `axismeld_workspace_windows.py` |
| RET-12 | [常规与六个专业](development/2026-12-16-workspace-presets.md)，检查原生编辑器子类型与 F2～F6 | `axismeld_workspace_presets_test.py`、`axismeld_personal_workspaces.py` |
| RET-13 | [属性编辑器](development/2026-12-16-property-tabs.md)切换选中项、不同视图与完整原生入口 | `axismeld_property_tabs.py` |
| RET-14 | [通道盒录入](development/2026-12-16-channel-input.md)与[改动前对照](compatibility/2026-12-16-channel-input.md)，检查绝对值、活动项、锁定、撤销 | `axismeld_channel_numeric.py` |
| RET-15 | [工具箱](development/2026-12-16-toolbox.md)双击设置、最近工具与模式隔离 | `axismeld_toolbox_events.py` |
| RET-16 | [时间轴](development/2026-12-16-frame-step.md)逐帧、按步长跳转和原生回退 | `axismeld_maya_timeline_events.py`，使用 `maya-timeline` 套件 |
| RET-17 | [侧栏输入焦点](development/2026-12-16-sidebar-focus.md)，复测三个页签、框内与场景重做、改绑与原生回退 | `axismeld_sidebar_focus.py`，另跑 `--modes` |
| RET-18 | [底部搜索命令](development/2026-12-16-status-search.md)，复测单视图、多视图、四视图、无视图回退、撤销与独立编辑器 | `axismeld_status_search.py` |
| RET-19 | [集合成员选择](development/2026-12-16-layer-members.md)，核对单击与 Shift、撤销、不可选和局部集合 | `axismeld_layer_members.py` |
| RET-20 | [集合归属修改](development/2026-12-16-layer-edit.md)，核对多集合、最后归属、共享场景、实例循环和重开 | `axismeld_layer_edit.py` |
| RET-21 | [Cycles 同步渲染](development/2026-12-16-render-context.md)，核对界面同步完成、异步作业、取消、像素变化和视图重绘 | `axismeld_render_context.py` |
| RET-22 | [Windows 崩溃报告](development/2026-12-16-crash.md)，核对本地、授权、禁网和撤销 | `axismeld_crash_report.py` |
| RET-23 | [工具拖选](development/2026-12-16-tool-select.md)，普通启动后复测手柄、左拖与修饰键 | `axismeld_tool_select.py` |
| RET-24 | [拖回侧栏](development/2026-12-16-redock.md)，核对单页拖手、页签、隐藏和取消 | `axismeld_sidebar_return.py` |
| RET-25 | [工作区菜单](development/2026-12-16-workspace-popup.md)，核对工程名称、个人配置和五个菜单集 | `axismeld_workspace_popup.py` |

[Windows 安装器](development/2026-12-16-installer.md) 使用 `tools/axismeld/installer/build.py` 从已校验的 ZIP 构建。按 `tools/axismeld/installer/verify.py` 在新目录检查安装、已有目录保护、快捷方式和损坏输入。

**回归旧功能**　复测 RET-06～08 的整页工具架、停靠收拢、视口与热盒，再复核 RET-01～05 的重启、旧文件、插件和多屏组合，旧编号中的界面切换按 RET-04 操作。BAR-01～11 侧重全部旧入口和用户配置，DOCK-01～20 侧重页签、停靠与重开。BAR-12 需有 Maya 授权的机器。实际客户项目、物理设备、复杂插件与异机编译仍需验证。新增建模、UV、骨骼和蒙皮算法保持暂停，3ds Max 暂缓。

<details>
<summary>历次工作区、输入与界面交付记录（其中“本批”和统计只适用于原版本）</summary>


## 2026-12-15 · Maya 常规工作区与个人工具架

[Windows x64 生产验证预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-production-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/tree/fb6be61147fb80b1de4669021bd5d681009bd7ea) · [验收记录](compatibility/2026-12-15-production-acceptance.md) · [操作说明](development/2026-12-15-maya-general.md)

使用 Maya 键位后点工作区栏 Maya。保留原生工作区、模式菜单、24 个原生编辑器入口和完整原生工具。窗口另开、面板原位切换；工具架支持中键拖放、Ctrl+Shift 菜单添加及独立个人配置。按 [UI 路线](development/2026-12-15-maya-ui-roadmap.md)继续完善任意停靠和页签组、范围滑块与个人工具架。新 Windows 环境按 [独立构建说明](development/2026-12-15-reproducible-windows.md)验证。

目录 515 项，当前 498 项，历史 17 项。保留 47 条人工记录，当前待测 453 项，含 PR-01～11。实机与模拟输入、独立回读与真正第二台电脑测试分开记录。部分 UI 测试窗口可能切到前台。

## 2026-12-15 · 工具栏、热盒和菜单切换

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-unified-tools-preview) · [验收记录](compatibility/2026-12-15-unified-tools-acceptance.md) · [源码与校验值](compatibility/2026-12-15-unified-tools-preview-snapshot.json)

[交互](development/2026-12-15-unified-tools.md)、[菜单和中文](development/2026-12-15-unified-ui.md)、[输入](development/2026-12-15-unified-input.md)的优先开发内容已实施。单击工具栏在松开时切换。展开菜单后退出不提交。切割后从 Shift＋右键选挤出、输入距离、按 W 能逐步撤销及重做。实测差异见 [Maya 鼠标操作](compatibility/2026-12-15-unified-tools-maya.md)。

按[试用指南](development/2026-12-15-windows-pilot.md)检查 UT-01～15，保留[待验证及暂停项](development/2026-12-15-pending-work.md)的边界。

## 2026-12-15 · 操纵器拖动与工具键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-drag-keys-preview) · [验收记录](compatibility/2026-12-15-drag-keys-acceptance.md) · [源码与校验值](compatibility/2026-12-15-drag-keys-preview-snapshot.json)

[两端实测](development/2026-12-15-drag-keys.md)覆盖左键和中键各 36 组时序。手柄拖动中忽略工具键，松手后重新按键可切换。菜单启动的待确认编辑保留直接交接。用真实标题栏补测原生移动、旋转、缩放。多切割不增加单点几何，主回车与小键盘回车均跳过空记录。

复测[试用指南](development/2026-12-15-windows-pilot.md)与 DK-01～06。检查用户扩展和真实设备时保留原生按钮与菜单入口。

## 2026-12-15 · 确认编辑与切换工具

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-handoff-preview) · [验收记录](compatibility/2026-12-15-tool-handoff-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-handoff-preview-snapshot.json)

[窗口管理器的工具交接](development/2026-12-15-tool-handoff.md)按生效键图和工具注册表处理，包括改绑、运行时新增工具和原生交互编辑。对可确认的编辑先提交，再正常派发目标键。其他输入框、操作专用按键和未完成的多步操作仍由原处理器决定。不要把手动回车注入空闲视窗。

[Maya 实测](compatibility/2026-12-15-maya-tool-comparison.md)覆盖落段、单点、手柄松开前后、选择和新建。按新键立即切换与 Maya 的拖动中行为不同。用[试用指南](development/2026-12-15-windows-pilot.md)在副本验证 TH-01～08。

## 2026-12-15 · 工具切换与 Maya 中文术语

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-switch-preview) · [验收记录](compatibility/2026-12-15-tool-switch-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-switch-preview-snapshot.json)

已在 3D 视窗对象和网格编辑模式接入当前工具键的确认与切换。多切割已落段、倒角、内插、变换、挤出移动和滑移保留结果。空切割与环切悬停不生成编辑。切换后保留 Q/W/E/R 工具环。表达式和相对角度参照边有专用按键。后续扩展先区分预览、已写入和无编辑三种状态，再复核取消和撤销边界。鼠标点击工具栏的跨工具确认尚未接入。

[操作速查](development/2026-12-15-windows-pilot.md) · [设计](development/2026-12-15-tool-switch.md) · [中文来源](development/2026-12-15-maya-terms.md)。新增 TK-01～12，延续已有人工记录。生产试用仍使用副本，保留 Alpha 基线和 FBX 的风险提示。

## 2026-12-15 · 视窗最大化与专注模式

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-panel-display-preview) · [验收记录](compatibility/2026-12-15-panel-display-acceptance.md) · [源码与校验值](compatibility/2026-12-15-panel-display-preview-snapshot.json)

当前发布源码和原生构建为 `7bf2fd5e3b8aa78d56bddd66981ae8ecefdb87c8`。按[设计](development/2026-12-15-panel-display.md)保留 UI、交互、键位范围及 Blender 原有入口，继续维持全部菜单平铺。生产试用流程、恢复和限制见[指南](development/2026-12-15-windows-pilot.md)。当前仍有 401 项待人工。

## 2026-12-15 · Ctrl＋A 与属性、通道入口

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-attribute-channel-preview) · [验收记录](compatibility/2026-12-15-attribute-channel-acceptance.md) · [源码与校验值](compatibility/2026-12-15-attribute-channel-preview-snapshot.json)

当前发行源码为 `5a450a8b8732a78d7ee86c0177de0b31e69cc2b2`，开发与验收文档仍在 `axismeld/phase-2a`。四种模式采用 Maya 式 Ctrl＋A 和 Ctrl＋Shift＋A。保留原生选择菜单、权重绘制回退、菜单集与全部 Blender 入口。AC-01～08 已同步。按用户要求仅做界面、交互和键位，未适配的功能继续灰显。

## 2026-12-15 · F2～F6 与标题栏滚动

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-menu-sets-preview) · [验收记录](compatibility/2026-12-15-menu-sets-acceptance.md) · [源码与校验值](compatibility/2026-12-15-menu-sets-preview-snapshot.json)

发行源码为 `b80a968430334f353ce5764859a5402eb5fb9c9b`，`axismeld/phase-2a` 另有验收文档提交。F2～F6 切换五个菜单集，视图 → 视窗菜单可切回 Blender 或跟随工作区。保留所有 Blender 界面入口和原生滚动。仅做界面、交互和快捷键，未接入的功能继续灰显。MS-01～07 已加入测试页。Ctrl＋A 本版仍为全选。以下按历史版本查阅。

## 2026-12-15 · 右侧工具面板与空白右键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-empty-rmb-preview) · [验收记录](compatibility/2026-12-15-empty-rmb-acceptance.md) · [源码与校验值](compatibility/2026-12-15-empty-rmb-preview-snapshot.json)

功能提交为 `c7c115f9dd1668117b19c061d0f94819c004f1d3`，功能分支为 `axismeld/phase-2a`。附带的交付文档提交可以比发行标签更新。用户指定只推进界面、交互和快捷键，保留子级维持灰项。下方为旧版记录。

## 2026-10-29 · 自定义属性参数窗口交付

**当前交付：自定义属性参数窗口修复预览。** 版本 `axismeld-2026.10.29-custom-property-preview`；[下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.29-custom-property-preview)。 [本批验收](../docs/compatibility/2026-10-29-custom-property-acceptance.md) · [集中指纹与验证快照](../docs/compatibility/2026-10-29-custom-property-preview-snapshot.json)。

继续以 UI、交互和 Maya 2026 默认快捷键为优先；新增建模、Skin/Skeleton、UV 算法保持暂停。 CP-01～CP-05 与原 PN-01～PN-06 继续待人工；物理鼠标操作、物理 F3 搜索、双语和高 DPI 可读性及完整视觉布局仍待人工验收。

下方既有日期记录保留为历史；当前版本以上段和本批快照为准。

## 2026-10-29 · 属性导航交付

**当前交付（2026-10-29）：Transform / Modifiers 属性导航预览已发布并核验。** 在现有界面中打开 Blender 原生变换与修改器属性，保留中英文显示、18px 伴随列表与现有交互；不增加建模算法。 [下载完整预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.29-property-navigation-preview)；功能/native 源码 `45a5a51a01925164f11dcf4ce1ecbb8be217dced`，固定 Blender 5.4 Alpha upstream `754ebe3c4b4e1402a159df6e1e58823cc93ef887`。

10 组 127 项针对性 Python、当前真实事件 hotbox-repost、最终安装和独立解压副本各 14 项 GUI、本地网站 14 项浏览器检查通过。完整包 6,533 文件、154 选定资源，stage/extract、匿名下载和公开包工厂启动通过。ZIP 280,173,712 字节，SHA256 `88c3a3728bed8f3d83fd6229545a06493c071ffc4e458b27c482cff048027858`；EXE SHA256 `e85cc631490981c0a4893ffd6fe60b4bc70c2534108c21c181219c86772a74a4`。本批为 Python 改动且 buildinfo OFF，EXE hash 与双语基线相同；如实记录，不称独立可复现重编证明。

公开目录 400 项（当前 386、历史 14），47 项仅为历史已测；当前初始待测 339、全表初始待测 353。本批新增 PN-01～PN-06，六项均待人工；既有编号与人工结果保留。

实际 GUI 验证覆盖原生 RNA 属性与 operator/Undo：最终安装候选 14 项、独立解压运行副本 14 项通过；物理 F3 键盘搜索和字段鼠标编辑未自动化，仍待人工。启动截图存在覆盖视窗的启动模态框，不能据此宣称全部视觉布局已验清。

继续 UI、交互与 Maya 2026 默认快捷键优先；新增建模、Skin/Skeleton、UV 算法暂停。后续可按用户反馈改进既有 Options 体验，不自动开启新算法开发。

公开 Pages 本批六资源已逐字节核验通过，提交 `22f6ad60ddac2261e44ac26e64540dc8b390f74b`；最终网站配置下 14 项浏览器检查通过。 详见[本批验收](compatibility/2026-10-29-property-navigation-acceptance.md)与[发布快照](compatibility/2026-10-29-property-navigation-preview-snapshot.json)。

当前人工维护且按入口分组的 tools/testing_site/catalog.json 是公开目录权威来源。不要运行旧 tools/utils/axismeld_public_test_catalog.py 导出：它遗漏多段 BI 编号和新组，会把当前目录回退；同步维护人工 ledger 与按入口索引。

以下原日期记录保留历史证据；当前交付与计数以上段及本批快照为准。

本页面向未读过聊天记录的开发者和 Codex。首批 GUI 收敛的历史起点为 `b9d0977557c6e2991810bc91f3f9d6b117a16eb8`；本批版本见下文，执行前核对远端与当前源码。新算法仍暂停，不因 UI 实施完成自动启动 A2。

**当前接续（2026-10-13）：双语 GUI 完整预览已公开交付。** 标签保留 `axismeld-2026.10.12-bilingual-ui-preview`。仅 English（`en_US`，ID 1）和简体中文（`zh_HANS`，ID 13），默认英文；原生词库与补词覆盖固定热盒、菜单、Options、灰说明及内置 Rigify，保留实际数据名/18px/既有交互。[本批验收](compatibility/2026-10-13-bilingual-ui-acceptance.md)记录构建、翻译、迁移、GUI 与几何结果。完整[双语预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.12-bilingual-ui-preview)已公开发布；功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，运行 EXE 与本批验证相同。6,532 个发行文件、153 项选定资源、独立解压/工厂启动、匿名下载和公开包 3,737 源词运行时已核验。Pages `af31ae30e55c79781b3ff42e8d811d2f71ca7725` 的六个公开资源逐字节一致。 详见[发布快照](compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)；按入口人工测试仍未由自动化完成。

**上一已核验交付（2026-10-11 18px companion preview）：热盒下方列表 18 像素预览已发布。** 仅将热盒下方伴随列表及其级联普通行高设为 18 逻辑像素（100% 界面缩放），Options 宽 18、细分隔 4.5；文字、图标、列宽和留白沿 18/24 的局部比例同步，高 DPI 保持 Blender 界面缩放规则；周围方向按钮、四视图间隔、主热盒栏及普通原生菜单保持原尺寸。完整条目、底部避让和说明无空间时隐藏的规则保持，不折叠、不滚动，不随窗口继续缩小。 沿用 Blender 5.4 Alpha 固定上游 `754ebe3c4b4e1402a159df6e1e58823cc93ef887`，本批未再次合并上游。6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过。[下载新版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-18px-companion-preview)，源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`；匿名下载、干净解压及工厂启动已核验。详见[本批验收](compatibility/2026-10-11-18px-companion-acceptance.md)与[发布快照](compatibility/2026-10-11-18px-companion-preview-snapshot.json)。本批 Pages `b448822d223e` 的 6 个公开资源逐字节核验通过。公开目录 345 项（当前 331、历史 14），47 项仅历史已测，当前初始未测 284、全表初始未测 298；最新标记 GU-28。既有编号与人工结果保持，自动化不替用户勾选。新增建模、Skin/Skeleton、UV 算法继续暂停。

</details>

## 1. 先用正确分支

仓库：<https://github.com/AngelHob/AxisMeld>。最新开发在 **`axismeld/phase-2a`**，默认 **`axismeld/integration` 不是最新功能代码**；`gh-pages` 仅承载公开静态页。不要自动合并功能分支到默认分支或改写历史。

优先在本机 D 盘独立源码目录工作；盘符不同可换，禁止照搬另一台机器的 CMakeCache、虚拟环境或旧安装路径。新建克隆、Git LFS 和依赖的完整命令见 [BUILD_AND_DELIVERY](BUILD_AND_DELIVERY.md)。已有 checkout 先做只读检查：

```powershell
git status --short --branch
git remote -v
git branch --show-current
git log -5 --oneline
```

有未提交改动先辨认来源，不执行 reset/clean 或覆盖。`git pull` 不是上游升级授权；只更新用户项目对应分支。Blender 上游更新作为独立批次处理。

## 2. 阅读顺序

1. 根目录 [AGENTS.md](../AGENTS.md)：热盒与交付硬约束。
2. [ROADMAP](ROADMAP.md)、[CURRENT_ISSUES](CURRENT_ISSUES.md)、[CHANGELOG](CHANGELOG.md)：现状、下一批和已修复事项。
3. [构建与交付](BUILD_AND_DELIVERY.md)、[Controls 验收](compatibility/2026-12-15-controls-acceptance.md)，核对源码、标签、依赖及待测范围。
4. 按具体模块阅读[工作流分工](development/2026-12-15-team-modules.md)、[UI 阶段表](development/2026-12-15-maya-ui-roadmap.md)与关联设计。
5. 当前模块源码、测试和[人工总清单](compatibility/2026-09-14-manual-test-ledger.md)。历史架构、旧 plans 用作背景；冲突时遵循用户后续决定及当前总览。

不依赖 Codex 私人记忆、原电脑会话或某个已安装技能。若新机器没有同名技能，按仓库文档完成设计、针对性验证和交付，不因此停工。

## 3. 应当同步什么

| 内容 | 获取方式与边界 |
|---|---|
| 源码、设计、接续提示词、测试、Maya 功能身份参考 | 开发分支 Git；参考资料是功能身份/层级/差异记录，不是 Autodesk 安装文件或实现源码 |
| Rigging 默认资产 | `release/datafiles/startup.blend` 已单独采用普通 Git 二进制；不得误恢复为新 LFS 指针 |
| 其他 LFS 资产和预编译依赖 | 按构建文档从 Blender 官方源获取；按提交固定子模块，不跟随其远端 main 漂移 |
| 可直接运行的已发布环境 | 下载 GitHub Release ZIP 及 `.sha256`；完整解压，先运行验证器，再启动；不需要复制原电脑候选目录 |
| 测试步骤和公开反馈 | Git 中 catalog/ledger，GitHub Pages 和 Issues；保留 ID 与版本 |
| 某人的浏览器测试记录 | 当事人从网页导出 JSON 自行转移；当前页面没有跨设备自动同步，也没有 JSON 导入功能，不承诺导出后自动恢复勾选 |
| 编译缓存、SDK、工具链 | 在新机器安装/重建；不提交 CMakeCache、整个 build tree、PDB 或库缓存 |
| 登录、凭据、个人偏好、私人场景 | 留在各自机器，由用户配置；不上传 token、Git credential、个人 userpref/startup 或私人站点数据库 |

公开快照记录前一发布的校验值和验证范围，不是原始本机日志全集。新机器生成的新回执属于新证据，不覆盖历史发布记录。

## 4. 首次接手的验证与交接成果

1. 确认源码分支和干净程度，确认 `startup.blend` 不是 LFS 文本指针，核对依赖和工具链。
2. 跑构建文档中的不依赖 Blender GUI 的菜单/目录/网站检查。失败先定位版本和环境，不用删断言让它通过。
3. 已发布 ZIP 按对应侧边 SHA256 和快照核验；`tools/utils/axismeld_release_audit.py` 只支持固定 9 月 17 日 Rigging 包。本批完整新 native 使用 `tools/utils/axismeld_native_preview_audit.py` 的 candidate/staging/extract 检查，按 BUILD_AND_DELIVERY 操作。静态核验不证明新机器已经完成编译或 GUI 验收，不混用旧包与新源码回执。
4. 准备新机器原生构建并用隔离配置启动。若本批只改 Python 可针对性验证，但 `startup.blend` 或 C++ 有变化必须重新编译内嵌资源，不能复用旧 exe。
5. 简短报告本机源码 SHA、运行 exe 的来源、检查结果与当前限制，然后继续选定的有界任务。没有图形环境时仍完成可做的开发/结果测试，GUI 留作明确待验收项，不能冒称已经运行。

## 5. 界面验证与下一步

按[当前优先级](ROADMAP.md)选择一项任务。[原生视图栏和独立显示](development/2026-12-15-viewport-strip.md)、[按钮配置](development/2026-12-15-bar-controls.md)、[停靠](development/2026-12-15-docking.md)均已有实现。使用当前提交的安装件验证复现步骤。旧回执可帮助定位回归，不能代替新版本验证。

<details>
<summary>双语界面阶段的记录与历史待办</summary>

先读[双语设计](development/2026-10-12-bilingual-ui.md)和最新 CHANGELOG，核对当前源码、未提交改动及最终新原生候选身份。固定 upstream 沿用上一批，旧包及[18px 验收](compatibility/2026-10-11-18px-companion-acceptance.md)只用作历史基线；本批同时改变原生语言、标签绘制/测量和安装规则，必须新构建/干净安装，不能用 Python overlay 或旧 EXE。

- 翻译入口：`scripts/modules/axismeld/translations.py` 与各补词文件，经 `scripts/startup/bl_operators/axismeld.py` 内置注册；原生语言在 `blt_lang.cc`，安装规则在 `source/creator/CMakeLists.txt`。英文目录和稳定 ID 保持，翻译只在显示边界发生；IFACE/TIP/菜单上下文与测宽使用一致译文。
- 数据与布局：工作区真实名称不改写，内置标签显示中文，旧“建模”继续识别；对象/骨骼/材质等名称与路径保留。默认仍为 Blender 键位及 Layout、英文界面，主动选择 Maya 预设后再验证对应菜单。伴随列表仍 18 逻辑像素，不折叠/不滚动，方向按钮与 Views 间隔不缩小。
- 本批新构建/安装/原生测试及实际翻译覆盖已通过：6,529 个安装文件、153 项选定资源、2 组 114 项原生与 7 组 90 项 Python；3,737 个固定源词、129 项原生按钮及英文往返通过。EXE 与具体回执见双语验收，功能/native 源码为 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，身份见双语发布快照。
- 真实迁移 baseline-05 的 5 种旧偏好、verify-04 的 7 次新进程全部通过；中文保存重启及重载工厂启动布局保留已保存 prefs 已核验。测试在 `tests/python/axismeld_bilingual_language_migration.py`；后台 predicate 报告明示实际数据上下文、OBJECT 模式与未验证 GUI 切换，真实 GUI 切换另由最终 52 条记录验证。保留旧失败和隔离种子。
- 既有三套交互、最终双语 GUI 52 条记录、中文低窗口说明及英文 100%/150% 的 18/27px 几何通过；方向按钮与既有基线一致。88 项实际 Views 净间隔比较也通过；完整 ZIP/解压/启动、匿名下载、公开包双语运行时和 Pages 六资源均已核验。不新增算法。

当前输入导出为 58 默认命令、60 条含别名绑定、7 个操纵器辅助入口、3 个原生模态持键入口、499 条原生继承、45 条移除、187 个受保护 keymap；基准/生成 keymap 为 281/282。原 18+2 输入参考已闭合；原生继承不宣称 Maya 等价。

- 当前上下文入口：`context_conversion_hotbox.py`、`edit_preselection.py`、native hotbox；确认组件后才写选择，终结回调处理独立原生模态取消，不通过 Python 定时器写回旧 BMesh。
- 持键入口：`history_hotbox.py`、`AXM_history_hold.hh`、`transform_axismeld_snap.cc/.hh`。A 的动作延后至 A 释放，旧队列绑定原目标；临时吸附归一次 TransInfo，不持久写入用户设置或 Redo。
- 菜单入口：`workspace_menu_catalog.py`、原生 UI 宿主及本批菜单审计；保持批准的七根/两根、灰项、右侧齿轮、真实原生 provider 和插件回调。
- File 入口：只开放 `file.open` / `file.save_as`，无默认快捷键，保留独立 Options 灰占位。精确 token 穿过未保存场景/修改图像确认，只绑定对应文件选择器；取消、失焦和窗口销毁不能残留松键所有权。不得替换为全局拦截或绕过确认，见 [File 设计](development/2026-10-11-file-window-release-design.md)。
- 上一 18px 批次的实际事件 suites 为 hotbox-repost、context-entries、tools，另有 companion 新旧像素比较；这些是历史对应版本的证据。本批已全新运行既有三组及最终 bilingual，另测中英文几何与说明；实际退出码、日志、显示条件和新 EXE 身份见双语验收，未复制旧 PASS。

D/C/F12/1/2/3 及 Shift+J 的缺口分别涉及独立枢轴、曲线最近点、UV 选择域、可恢复预览和相对吸附，不用近似操作冒充完成。独立 Vertex Face、Isolate 动态书签提供器、Skin/Skeleton/建模/UV 新算法继续后置，Global 缩放继续搁置。

公开目录为 394 项（当前 380、历史 14），保留 47 项历史已测标记；当前初始未测 333、全表初始未测 347。本批新增 49 项 BI 验收，新增标记共 50 项（含保留 GU-28）。既有编号与人工结果保持，自动化不替用户勾选。 本地网站 14 项浏览器检查通过；网页勾选属于各访客浏览器，GitHub Issue 才是共享反馈，Pages 本批六资源逐字节核验通过。

后续优先处理新构建的具体 UI/输入反馈与显示/手感验收，保留已通过的实现和回归。阶段收敛后先向用户报告范围与限制，恢复功能开发须由用户决定，不自动回到旧 A2 队列。

</details>

## 6. 每批如何交付

按 [AGENTS](../AGENTS.md) 更新设计、CHANGELOG 和有变化的测试条目，执行相称验证，再 commit/push 并核验远端 SHA；用户已授权每批开发完成上传 GitHub，不需要重复确认。未通过的必要检查不得用“已完成”掩盖。

Pages 只同步前端运行资源。维护者先验证源码、包和解压启动，发布后检查匿名下载和线上字节。参与者提交的分支与目标分支见[贡献者指南](../CONTRIBUTING.md)。

<details>
<summary>更早版本的发布与构建记录</summary>

完整[双语预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.12-bilingual-ui-preview)已公开发布；功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，运行 EXE 与本批验证相同。6,532 个发行文件、153 项选定资源、独立解压/工厂启动、匿名下载和公开包 3,737 源词运行时已核验。Pages `af31ae30e55c79781b3ff42e8d811d2f71ca7725` 的六个公开资源逐字节一致。 具体 ZIP/EXE 校验值见[双语快照](compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)。上一已核验完整 [18px companion preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-18px-companion-preview) 已发布；源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`，基于 Blender 5.4 Alpha。ZIP 303,157,284 字节，SHA256 `c7937d5fa1b29c723db91ffbbcf64b600983f3a9ba3b67566d4b343a516771f6`；EXE SHA256 `1771b999626225aaeecf2e911f7cd8d06149d466485679bc136cd1fe961324fc`。候选、本地解压包及匿名下载解压包工厂启动通过；本地解压包的列表 GUI 也已通过。[发布快照](compatibility/2026-10-11-18px-companion-preview-snapshot.json)保存精确指纹。旧预览包保留。本批 Pages `b448822d223e` 的 6 个公开资源逐字节核验通过。

历史 A1 另发的 Skin weights 预览包（Python 源码 bf35ab393b7c）复用 Rigging native，旧 tag 和历史测试结果保持；对应记录为 compatibility/2026-09-17-skin-weights-snapshot.json。

9 月 18 日新环境曾从 `33dd3a3e591b` 完成原生构建和指定测试，当时没有另发该 native 的 ZIP；这段历史不代表本批 GUI preview 未发布。步骤与限制见 BUILD_AND_DELIVERY。固定旧 native 的 Python 打包器不适用于包含本轮 CMake 改动的 HEAD，不能因只计划修改 Python 就绕过它的源码白名单。

</details>

若新机器无法登录 GitHub，可先完成本机可验证工作并准确说明推送阻碍。不要向用户索取令牌粘贴进对话或文档。使用该机器已有的 Git 凭据管理器或用户自行登录。

给另一台 Codex 的完整文本见 [CODEX_HANDOFF_PROMPT](CODEX_HANDOFF_PROMPT.md)。

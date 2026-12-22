# Windows 构建、验证与交付

本轮先完成[主界面与建模功能](development/2026-12-20-interaction-map.md)，开发阶段仅记录待验路径。功能完成后再按改动范围逐项验证。[整包长测清单](compatibility/2026-12-18-deferred-package.md)留到首个可用版本集中执行，以下发布步骤不随日常开发触发。

## 内置 CAD 交付

自 0.1.3 起，安装包与便携版包含离线 CAD。先按[五份固定输入与源码重建](development/2026-12-22-cad-delivery.md)准备 `AXISMELD_CAD_INPUTS`，打包命令加 `--cad-inputs $env:AXISMELD_CAD_INPUTS`。核对同版本独立 CAD 源码归档与摘要，并随两种应用包一同发布。分发版不需要用户自行安装扩展。只运行 CMake 生成的未打包目录，尚未包含这些外部文件。

## 0.1.1 起的试用版交付

先读[三段版本号](development/2026-12-21-preview-version.md)和[构建命令](development/2026-12-15-reproducible-windows.md)。公开包、清单和卸载项共用 AxisMeld 版本号，保留 Blender 接口版本。0.1.1 的上一版是 2026.12.21-RC6。后续每次发行都提高版本号，公开回读后再更新测试站。

公开下载确认后，同步 `tools/testing_site/config.json` 和 `gh-pages` 的 `config.json`。开发分支与默认分支的 `README.md` 和 `.github/README.md` 都有下载入口。GitHub 首页优先展示后者。请用未登录的浏览器打开仓库首页和测试页，核对安装包、便携版与发布说明的实际链接。每个附件地址应与本次 GitHub 发布记录中的 `browser_download_url` 一致。

## 开发构建与启动

开发构建使用 `blender.exe`。发行 ZIP 根目录唯一的启动程序为 `AxisMeld.exe`。两者 SHA-256 一致，发布工具同时检查 DLL、脚本、许可证和入口数量。普通首次启动必须直达 Maya，另跑 `tests/python/axismeld_interface_startup.py` 观察第一帧、偏好切换与工程重开。命令行 `--factory-startup` 仅供上游基线对照，无法代替这一检查。

1. 第一次参与请先读[贡献者指南](../CONTRIBUTING.md)。纯 Python 检查无需 CMake 和预编译库。
2. 需要编译时使用完整历史和完整工作树。跳到[依赖与拉取命令](#dependencies)，准备 Windows x64 库与 LFS，再按[独立构建与验证](development/2026-12-15-reproducible-windows.md)执行。已有完整克隆的开发者直接从依赖步骤开始。
3. 要验证已发布安装包或 ZIP，请使用 [0.1.2 验收页](compatibility/2026-12-22-0.1.2-windows.md)中的程序提交、安装器提交及独立校验值。构建自己的改动时用自己的已提交源码和新的工作目录，不复用已发布标签。

### 崩溃报告、拖选、侧栏与工作区回归

侧栏回归包括同组页签。确认中英文各两次 `same group` 成功，合计 8 条 `RETURN_OK`。保留原视图的标识、宽度和其他页签。

运行安装回归请确认程序实际加载的 scripts 与本次源码对应。CMake 将应用安装到另一文件夹时，构建目录 bin/Release 可能遗留旧脚本。可在临时目录复制构建树 tests/python/CTestTestfile.cmake，只把其中的 Release 程序路径改为本次完整安装的同摘要程序。用 `ctest --test-dir <临时目录> -C Release -R "^axismeld_" --output-on-failure` 运行 6 个应用测试。原来的 4 个原生单元测试在构建树运行。GUI 桌面测试会清理外部 BLENDER_SYSTEM_ 环境变量，仅设置资源环境变量不能替换完整安装。

层编辑器回归继续由 3 个独立后台进程读回临时副本，检查 `ALPHA_PASS` 三项。渲染上下文回归另在有界面的窗口中验证 Cycles 同步调用。旧版风险见[已知问题](CURRENT_ISSUES.md)。

[公开标签](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-redock-preview) `axismeld-2026.12.16-redock-preview` 对应功能提交 [`2fbf6ec9b1e864d97ce8e19d8532704833a8891f`](https://github.com/AngelHob/AxisMeld/commit/2fbf6ec9b1e864d97ce8e19d8532704833a8891f)。与[上版 Crash](compatibility/2026-12-16-crash-acceptance.md)对照时分别使用独立目录和配置。[上版标签](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-crash-preview) · [上版源码](https://github.com/AngelHob/AxisMeld/commit/0f6f3daeeaa97ae9e1a2f46a954d9d8508239a70)

历史对照可查 [Layers](compatibility/2026-12-16-layers-acceptance.md) · [Layers 标签](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-layers-preview) · [Layers 源码](https://github.com/AngelHob/AxisMeld/commit/3e40d2bfcd16f01c11acb76bf2ad471ca7b52125)

历史对照可查 [Focus](compatibility/2026-12-16-focus-acceptance.md) · [Focus 标签](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-focus-preview) · [Focus 源码](https://github.com/AngelHob/AxisMeld/commit/64f244625140654961b6e723c3f6aa757fa8201a)

历史对照可查 [Channels](compatibility/2026-12-16-channels-acceptance.md) · [Channels 标签](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-channels-preview) · [Channels 源码](https://github.com/AngelHob/AxisMeld/commit/a489c05cf961249191f74fd3a8288b0cfc5c9d88)

历史对照可查 [Workspaces](compatibility/2026-12-16-workspaces-acceptance.md) · [Workspaces 标签](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-workspaces-preview) · [Workspaces 源码](https://github.com/AngelHob/AxisMeld/commit/29c2b04857ef653143a3458b532afd9c4b821dc0) · [早期视口验收](compatibility/2026-12-16-continuity-acceptance.md)

从仓库根目录执行。`$exe` 指向安装完成的候选程序，`$previous` 指向上版程序，`$out` 指向本轮新建的独立输出目录。每个子目录交由对应脚本创建。普通启动结果与工厂模式测试分别记录。

```powershell
python -B tools/axismeld/quickcheck.py
python -B tests/python/axismeld_interface_startup.py --blender $exe --output "$out/startup"
python -B tests/python/axismeld_personal_workspaces.py --blender $exe --output "$out/personal"
python -B tests/python/axismeld_workspace_roundtrip.py --blender $exe --output "$out/projects"
python -B tests/python/axismeld_workspace_windows.py --blender $exe --output "$out/monitors"
python -B tests/python/axismeld_property_tabs.py --blender $exe --output "$out/attributes"
python -B tests/python/axismeld_crash_report.py --blender $exe --output "$out/crash-report"
python -B tests/python/axismeld_tool_select.py --blender $exe --output "$out/tool-select"
python -B tests/python/axismeld_sidebar_return.py --blender $exe --output "$out/sidebar-return"
python -B tests/python/axismeld_workspace_popup.py --blender $exe --output "$out/workspace-popup"
python -B tests/python/axismeld_render_context.py --blender $exe --output "$out/render-context"
python -B tests/python/axismeld_layer_members.py --blender $exe --output "$out/layer-members"
python -B tests/python/axismeld_layer_edit.py --blender $exe --output "$out/layer-edit"
python -B tests/python/axismeld_layer_render.py --blender $exe --output "$out/layer-render"
python -B tests/python/axismeld_sidebar_focus.py --blender $exe --output "$out/focus"
python -B tests/python/axismeld_sidebar_focus.py --blender $exe --output "$out/focus-modes" --modes
python -B tests/python/axismeld_status_search.py --blender $exe --output "$out/status"
python -B tests/python/axismeld_channel_numeric.py --blender $exe --output "$out/channels"
python -B tests/python/axismeld_hotbox_ui_runner.py --blender $exe --artifacts "$out/timeline" --suite maya-timeline
python -B tools/axismeld/check_interface_inventory.py --previous $previous --blender $exe --output "$out/inventory"
```

RET-22 在临时配置中复核[崩溃报告](development/2026-12-16-crash.md)，仅使用模拟接收端。RET-23 需普通启动验证[工具拖选](development/2026-12-16-tool-select.md)。工厂模式可能掩盖首次解析备用工具的问题。RET-24 复核[侧栏返回](development/2026-12-16-redock.md)前后的视图、窗口与分类。RET-25 在中英文下核对[工作区菜单](development/2026-12-16-workspace-popup.md)的工程改名与五个菜单集。上述脚本分别使用全新的输出目录，记录实际程序摘要、退出码和操作证据。

本版同时修改原生代码和 Python。按功能提交与上版源码的 `git diff --name-only` 确认编译单元、目标库、最终链接和双安装。核对完整安装和解压后的全部脚本。生成[安装器](development/2026-12-16-installer.md)时只使用本次验证过的完整 ZIP。按原始 ZIP、ZIP 校验文件、单文件安装器及其校验文件共四份资产核对发布记录和匿名回读。安装器 `--verify` 校验内嵌包，独立安装测试使用临时目录。

RET-21 使用[原生渲染上下文测试](development/2026-12-16-render-context.md)。在 Windows 临时桌面的 Vulkan、OpenGL 窗口分别测试启动时直接渲染、连续同步渲染和异步作业。检查 `result.json`、各进程的 `events.log` 与 `frames.json`，核对程序摘要、退出码、断言、写盘、像素、取消和重绘。另回归默认渲染菜单、按钮和 Ctrl＋Enter。

Render 版只改原生代码。复现该版请确认 `engine.cc` 已重新编译，`bf_render` 已重新链接，并从本次构建取得 Release 程序。完整安装的脚本和资源仍应与 Layers 一致，程序文件摘要必须不同。

RET-19 按[成员选择](development/2026-12-16-layer-members.md)检查选中范围、Shift 追加、撤销和原集合入口。RET-20 按[集合归属](development/2026-12-16-layer-edit.md)复测添加、移除、同一物体跨集合及跨场景的最后路径、撤销重做和保存重开。核对各自的 `result.json` 与窗口日志。只在副本检查实际渲染影响。

Layers 版本只改 Python。验证历史版本时仍需核对完整 ZIP、资源指纹、脚本和来源提交。

RET-17 先按[侧栏焦点设计](development/2026-12-16-sidebar-focus.md)核对同一视图与右侧三个页签的操作。检查 `events.log`、`events.json`、`result.json` 的输入状态、失败项和退出码。文字、数字编辑、用户重绑定和原生保护应分别核对。另用 `--modes` 核对各模式的选择工具和 Ctrl+A。

RET-18 按[底部搜索设计](development/2026-12-16-status-search.md)核对来源、命令执行与取消、无视图回退、控制台与信息窗口。确认 `AXISMELD_STATUS_SEARCH_PASS`。测试和试用安装用同一已校验 ZIP 分别解压，避免把测试产生的 Python 缓存复制到个人安装。

RET-14 复核[多选录入](development/2026-12-16-channel-input.md)、锁定项、撤销与原生数字框。RET-15 按[工具箱设计](development/2026-12-16-toolbox.md)用 `tests/python/axismeld_toolbox_events.py` 检查无修饰双击、最近工具和侧栏返回。RET-16 对照[时间轴](development/2026-12-16-frame-step.md)检查固定一帧与可配置步长。独立窗口事件和实体鼠标反馈分开记录。

对照[工作区与工程](development/2026-12-16-workspaces.md)和[属性页签](development/2026-12-16-property-tabs.md)核对 RET-09～13。清单差异还要检查实际入口。保留此前的停靠、工具架、输入、工程往返及重新解压验证，实体多屏、插件和生产工程另记证据。

<details>
<summary>以前各批交付记录（旧版本号、下载和计数仅供追溯）</summary>


## 2026-12-15 · Maya 常规工作区与个人工具架

[Windows x64 生产验证预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-production-preview) · [功能提交](https://github.com/AngelHob/AxisMeld/tree/fb6be61147fb80b1de4669021bd5d681009bd7ea) · [验收记录](compatibility/2026-12-15-production-acceptance.md) · [操作说明](development/2026-12-15-maya-general.md)

使用 Maya 键位后点工作区栏 Maya。保留原生工作区、模式菜单、24 个原生编辑器入口和完整原生工具。窗口另开、面板原位切换；工具架支持中键拖放、Ctrl+Shift 菜单添加及独立个人配置。按 [UI 路线](development/2026-12-15-maya-ui-roadmap.md)继续完善任意停靠和页签组、范围滑块与个人工具架。新 Windows 环境按 [独立构建说明](development/2026-12-15-reproducible-windows.md)验证。

目录 515 项，当前 498 项，历史 17 项。保留 47 条人工记录，当前待测 453 项，含 PR-01～11。实机与模拟输入、独立回读与真正第二台电脑测试分开记录。部分 UI 测试窗口可能切到前台。

## 2026-12-15 · 工具栏、热盒和菜单切换

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-unified-tools-preview) · [验收记录](compatibility/2026-12-15-unified-tools-acceptance.md) · [源码与校验值](compatibility/2026-12-15-unified-tools-preview-snapshot.json)

本批重新编译 Windows x64。公开包与上个预览版相较，运行文件更新了程序及 10 个脚本。匿名回读核对 6534 个发行文件和 156 个指定资源，复测 9 组窗口事件及跨版定时恢复。公开包默认 Blender，独立试用副本另设 Maya 键位和简中。

## 2026-12-15 · 操纵器拖动与工具键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-drag-keys-preview) · [验收记录](compatibility/2026-12-15-drag-keys-acceptance.md) · [源码与校验值](compatibility/2026-12-15-drag-keys-preview-snapshot.json)

本版重新编译 Windows x64 原生程序。第一次构建后复现鼠标松开时从原生菜单启动变换无法交接，修正启动事件判断后再次构建并复测。公开回读核对 6534 个文件、156 个指定资源和程序校验值，并重复 5 组窗口检查和跨版本定时恢复。公开包默认 Blender 键位，单独安装的试用目录使用独立偏好。

## 2026-12-15 · 确认编辑与切换工具

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-handoff-preview) · [验收记录](compatibility/2026-12-15-tool-handoff-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-handoff-preview-snapshot.json)

重新编译 Windows x64 Release。安装、打包、解压和匿名公开回读验证 6534 个发行文件、156 个指定资源和 EXE 校验值。两份解压版各复测 5 组视窗事件，含 73 项工具相关检查。安装版和匿名回读版各用独立进程验证从上版文件开始的定时恢复。公开包使用 Blender 默认预设。

## 2026-12-15 · 工具切换与 Maya 中文术语

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-switch-preview) · [验收记录](compatibility/2026-12-15-tool-switch-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-switch-preview-snapshot.json)

Windows x64 Release 重新编译。原生与 Python 源码对应同一提交。安装、打包、解压和匿名公开回读核对 6534 个发行文件、155 个指定资源和主程序 SHA-256。用独立的运行副本复测多切割、连续切换与修饰键。安装版和公开回读版分别从上版启动跨版本定时恢复检查。公开包沿用默认 Blender 键位，未写入个人偏好。

## 2026-12-15 · 视窗最大化与专注模式

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-panel-display-preview) · [验收记录](compatibility/2026-12-15-panel-display-acceptance.md) · [源码与校验值](compatibility/2026-12-15-panel-display-preview-snapshot.json)

本版重新编译 Windows x64 Release，原生和 Python 使用同一源码提交。与上版的有效安装文件相比，变更为主程序及六个脚本。打包、解压和公开下载回读分别做清单检查，下载版另跑跨版本修改与恢复。公开包不含个人偏好。

## 2026-12-15 · Ctrl＋A 与属性、通道入口

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-attribute-channel-preview) · [验收记录](compatibility/2026-12-15-attribute-channel-acceptance.md) · [源码与校验值](compatibility/2026-12-15-attribute-channel-preview-snapshot.json)

以 CMake 安装九个更新的 Python 文件并核对 Git 版本，原生 EXE 与菜单集版一致。快照分别记录本批、上一版和原生提交。28 项后台测试使用独立运行副本，未覆盖运行时脚本。安装包和匿名下载的 ZIP 各自解压后复测属性通道、菜单集与工具侧栏。

## 2026-12-15 · F2～F6 与标题栏滚动

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-menu-sets-preview) · [验收记录](compatibility/2026-12-15-menu-sets-acceptance.md) · [源码与校验值](compatibility/2026-12-15-menu-sets-preview-snapshot.json)

七个安装脚本变化，复用上一版原生 EXE。快照分别记录 sourceCommit 和 nativeSourceCommit。匿名分段下载后比对完整 ZIP 与校验文件的 SHA256，解压复核 6533 个文件与 154 项指定资源。独立副本完成按键、菜单切换和侧栏复测。下方旧版编译说明按版本区分。

## 2026-12-15 · 右侧工具面板与空白右键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-empty-rmb-preview) · [验收记录](compatibility/2026-12-15-empty-rmb-acceptance.md) · [源码与校验值](compatibility/2026-12-15-empty-rmb-preview-snapshot.json)

本版重新编译原生视窗交互并安装内置脚本。Buildinfo 关闭，通过清单和回执核对功能源码、原生 EXE 与 ZIP。公开包解压复测和站点检查见本批验收。下方记录仅适用于对应日期的构建。

## 2026-10-29 · 自定义属性参数窗口交付

**当前交付：自定义属性参数窗口修复预览。** 版本 `axismeld-2026.10.29-custom-property-preview`；[下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.29-custom-property-preview)。 [本批验收](../docs/compatibility/2026-10-29-custom-property-acceptance.md) · [集中指纹与验证快照](../docs/compatibility/2026-10-29-custom-property-preview-snapshot.json)。

继续以 UI、交互和 Maya 2026 默认快捷键为优先；新增建模、Skin/Skeleton、UV 算法保持暂停。 CP-01～CP-05 与原 PN-01～PN-06 继续待人工；物理鼠标操作、物理 F3 搜索、双语和高 DPI 可读性及完整视觉布局仍待人工验收。

本批为 Python UI-only，固定 Blender 5.4 Alpha 上游、Buildinfo OFF。源码/EXE/ZIP 与回执指纹集中于快照；不把 EXE 哈希相同视为独立可复现重编证明。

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

**当前完整预览包（2026-10-13）：双语 GUI，已公开交付并核验。** 预览标签保留 `axismeld-2026.10.12-bilingual-ui-preview`，归档名 `AxisMeld-2026.10.12-bilingual-ui-preview-windows-x64.zip`。本批新原生 build-attempt-03、干净安装、翻译/迁移/GUI/几何门禁均已通过，详见[双语验收](compatibility/2026-10-13-bilingual-ui-acceptance.md)；完整[双语预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.12-bilingual-ui-preview)已发布；功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，ZIP 280,173,522 字节、SHA256 `ecac6396176d6628141239070fc786672dfe20e4c475b7f9cdc6d9103fe91367`，EXE SHA256 `e85cc631490981c0a4893ffd6fe60b4bc70c2534108c21c181219c86772a74a4`。6,532 个发行文件、153 项选定资源、独立解压/工厂启动、匿名重下载及公开包 3,737 源词运行时通过；Pages `af31ae30e55c79781b3ff42e8d811d2f71ca7725` 六个资源逐字节一致。 [发布快照](compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)记录精确指纹，下方旧包段保留其历史口径。

**上一已核验完整预览包：18px companion preview。** 完整 [18px companion preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-18px-companion-preview) 已发布；源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`，基于 Blender 5.4 Alpha。ZIP 303,157,284 字节，SHA256 `c7937d5fa1b29c723db91ffbbcf64b600983f3a9ba3b67566d4b343a516771f6`；EXE SHA256 `1771b999626225aaeecf2e911f7cd8d06149d466485679bc136cd1fe961324fc`。候选、本地解压包及匿名下载解压包工厂启动通过；本地解压包的列表 GUI 也已通过。[发布快照](compatibility/2026-10-11-18px-companion-preview-snapshot.json)保存精确指纹。旧预览包保留。本批 Pages `b448822d223e` 的 6 个公开资源逐字节核验通过。6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过。本批 18 逻辑像素行高仅作用于 companion 下方列表及级联，100% 为 18px，高 DPI 沿用界面缩放。下方注明日期的历史构建与计数保持原口径。


更新：2026-10-13。下文 2026-09-18 工具链与测试记录保留历史口径。本页用于新 Windows 机器和新的 Codex 会话，从源码接续工作；不要求复制维护者的旧磁盘、候选安装、偏好或临时审计目录。开发方向另见项目路线图与交接文档，本页不扩大功能范围。

## 本批双语安装与验收要求（2026-10-13）

先读[双语界面设计](development/2026-10-12-bilingual-ui.md)。保留 `WITH_INTERNATIONAL`，仅编译/安装 `zh_HANS` MO；英文使用源码标签，语言清单来自 `release/datafiles/axismeld/languages`，仅 ID 1/`en_US` 与 ID 13/`zh_HANS` 两项。保留完整字体栈及中文字体，用户数据中的字符仍须可显示。验证实际安装清单和目录，不能仅检查 CMake 文本；旧安装前缀可能残留其他 locale，因此必须使用全新候选目录。

固定按钮复用原生简中词库并补词，覆盖原生 RNA/Menu/Panel、热盒、菜单、Options、灰项说明和内置 Rigify；实际测宽/绘制/说明排版须使用相同译文及正确上下文。保持 18px 伴随列表与既有输入交互，不改变工作区/对象/骨骼/材质等数据名称。内置工作区仅显示标签翻译，Modeling 的真实名称及旧“建模”识别保持；首次干净启动仍为 Blender 键位、Layout 和英文。

| 必须收齐的证据 | 本批状态与记录内容 |
|---|---|
| 原生构建与身份 | build-attempt-03 PASS、全新安装 6,529 文件及候选 153 项选定资源通过；原生 2 组 114、Python 7 组 90 通过。功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，EXE 见双语验收及发布快照，前序失败保留 |
| 实际翻译运行时 | translation-runtime-01 的 3,737 固定源词、开关/上下文/注册重载/数据名保护通过；final-native-candidate-01 的 129/129 原生检查与英文往返通过 |
| 真实偏好迁移 | baseline-05 五种旧偏好种子、verify-04 七次新进程全部通过；中文保存重启、重载工厂启动布局保留已保存 prefs，真实名称与 Modeling predicate 保持 |
| 当前候选 GUI 与几何 | 既有 hotbox-repost/context-entries/tools 和最终双语 GUI 52 记录通过；中文低窗全长 3 行/无空白隐藏/真实全屏恢复通过，英文 100%/150% 为 18/27px 且方向按钮与基线一致，88 项实际 Views 净间隔比较通过 |
| 完整安装与公开交付 | 本地两项语言/仅简中/字体及候选启动通过；6,532 发行文件与153选定资源、独立解压/工厂启动、匿名下载和公开包3,737源词运行时通过，Pages六资源逐字节一致；指纹见双语发布快照 |
| 人工目录 | 公开 catalog 394（当前 380、历史 14、历史已测 47、当前初始未测 333、全表初始未测 347）；新增 49 BI、50 新标记含 GU-28。本地网页 14 项检查通过，公开 buildId/下载已更新，Pages 六资源逐字节核验通过 |

迁移测试源码为 `tests/python/axismeld_bilingual_language_migration.py`；它在 Blender 内运行，外部编排须为每个用例设置独立 `BLENDER_USER_CONFIG`、隔离标记和输出目录。先用已核验旧完整包实际保存 Automatic、`fr_FR`、`zh_HANT`、`zh_HANS`、`en_US`，冻结种子和测试身份；随后用新候选复制隔离种子验证前三种回退 `en_US`、后两种保留，并验证中文保存/重启以及重载工厂启动布局保留已保存 prefs 后的原始工作区名称和 Modeling 功能识别。该重载实际调用 `wm.read_homefile(use_factory_startup=True)`，不重置全部偏好；后台 context override 的 predicate 检查不冒称 GUI 已切换，真实工作区切换由最终 GUI 验证。旧进程种子与新候选验证分别留证，不覆盖此前尝试，也不访问用户偏好。

双语 GUI 入口：`tests/python/axismeld_hotbox_ui_runner.py --blender <新候选exe> --suite bilingual --artifacts <新审计目录>`。后台覆盖与迁移不能替代图形桌面检查；验证后继续第 7/8 节的完整包与公开校验。新机器重建这些证据，不依赖维护者本机 audit/helper 路径，更不能复制其旧 PASS 文件。

</details>

<a id="dependencies"></a>

## 1. 正确分支、Git LFS 与依赖

仓库：<https://github.com/AngelHob/AxisMeld>。**当前开发分支是 `axismeld/phase-2a`**。本页核验时，远端默认 HEAD 仍指向旧的 `axismeld/integration`。默认分支的 Download ZIP 会拿错代码，也不会准备 Git LFS 和子模块。

克隆时保留 Blender 上游基线历史。仅阅读用的稀疏浅克隆缺少完整历史和源码，不能直接用于交付工具。

以下使用 PowerShell 7.3+（支持 `$PSNativeCommandUseErrorActionPreference`）；自行选择一个**没有空格**的新工作目录。路径只是示例，不是项目运行条件。`make.bat` 会拒绝含空格的源码路径。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$Work = 'D:\work\AxisMeld-dev'
$Repo = Join-Path $Work 'AxisMeld'
$Build = Join-Path $Work 'build-windows'
New-Item -ItemType Directory -Force $Work | Out-Null

# 分开取得普通 Git 内容和 LFS 内容，便于诊断下载失败。
$previousLfsSkip = $env:GIT_LFS_SKIP_SMUDGE
try {
    $env:GIT_LFS_SKIP_SMUDGE = '1'
    git clone --single-branch --branch axismeld/phase-2a https://github.com/AngelHob/AxisMeld.git $Repo
} finally {
    $env:GIT_LFS_SKIP_SMUDGE = $previousLfsSkip
}
Set-Location $Repo
git branch --show-current
git rev-parse HEAD
git status --short
git ls-remote --symref origin HEAD
```

已有 checkout 先检查未提交改动，再 fetch、切换正确分支和 `git pull --ff-only`；不要 reset/clean 覆盖未提交工作。构建前阅读根目录 [AGENTS.md](../AGENTS.md)、[CHANGELOG.md](CHANGELOG.md) 和本轮设计/验收文档。

- 多数图片、字体、二进制和 `.blend` 仍走 LFS。上游原有对象可从 Blender 官方 upstream 下载。
- **`release/datafiles/startup.blend` 是指定的普通 Git 二进制例外**，其 filter/diff/merge/text 均 unset。另有一张明确列出的参考 PNG 例外。`release/datafiles/icons/` 下的 AxisMeld 目标焊接、连接、折痕、追加多边形与四边形绘制五枚小图标同样逐个列为例外。保留全局 LFS 规则，参见[源码中的两枚建模图标](development/2026-12-20-git-icons.md)。
- 当前 startup SHA-256：`07ecbc61e9b9853ab0c81f84c628dc84d6ebebfc0be55d793bfe48f9fbe35382`。它是含 Rigging 的真实压缩 blend，不是 LFS pointer 文本。未来批准修改资产后，应同步更新验收与版本记录。
- `lib/windows_x64` 是独立 Git 子模块，里面的依赖也使用 LFS；根仓库 LFS 下载不能代替子模块下载。

```powershell
git lfs install --local
git remote add upstream https://projects.blender.org/blender/blender.git
git remote set-url --push upstream DISABLED
# 已有 upstream 时先核对 URL，省略 remote add，不覆盖个人远端。
git lfs pull upstream
git lfs fsck --objects
git check-attr filter diff merge text -- release/datafiles/startup.blend
Get-FileHash release/datafiles/startup.blend -Algorithm SHA256

# .gitmodules 的 update=none 需要显式启用，与 check_libraries.cmd 一致。
git config --local submodule.lib/windows_x64.update checkout
git submodule update --init --progress lib/windows_x64
git -C lib/windows_x64 lfs pull
git -C lib/windows_x64 lfs fsck --objects
git submodule status -- lib/windows_x64
```

只做当前 Windows 构建和 AxisMeld 自有测试时，可用以下两条命令替换上面根仓库的 `git lfs pull upstream` 和 `git lfs fsck --objects`，跳过上游测试样本。子模块步骤仍要执行。后续要跑依赖样本的上游测试时，先补齐那部分 LFS。

```powershell
git lfs pull -X 'tests/files/**' upstream
git -c 'lfs.fetchexclude=tests/files/**' lfs fsck --objects
```

完整 LFS/依赖下载可能较大；遇到缺失对象时保存 OID 并按固定来源补齐，不把 pointer 交给 CMake。当前 Windows 子模块 pin 是 `aa0c5db72fa9488bb685bdddbede780d19f483f5`；以源码 gitlink 为准，不自行切到子模块 main。

`make.bat update` 会经 `update_sources.cmd` 调用 `make_update.py` 更新源码与依赖，不是“仅补齐当前提交依赖”的命令。重现固定提交使用上述显式下载流程。

## 2. 工具链与验证边界

安装 Git for Windows + Git LFS、Visual Studio（Community 或 Build Tools）的 **Desktop development with C++** 工作负载（x64 MSVC、Windows SDK、CMake 工具）、PowerShell 7。独立测试需要普通 Python，站点逻辑测试另需 Node.js。新机器正常安装这些工具，不复制旧 Visual Studio 安装目录或认证配置。

2026-09-18 的独立 Windows 环境已用以下组合完成 `full developer with_tests` 的 Release 构建、干净安装和后台运行验证；这些是实测版本，不是全部受支持组合的声明。

| 项目 | 本次 VS 2022 核验值 |
| --- | --- |
| Visual Studio / 生成器 | VS 2022 Community 17.14.41 / Visual Studio 17 2022，x64 |
| MSVC | 编译器 19.44.35229；工具目录 14.44.35207 |
| Windows SDK | 10.0.26100.0 |
| CMake / CTest | 3.31.6-msvc6 |
| Git / Git LFS | 2.55.0.windows.1 / 3.7.1 |
| 普通测试 Python / 固定依赖 Python | 3.11.9 / 3.13.13 |
| PowerShell / Node.js | 7.6.6 / 24.14.0 |

此前 VS 2026 历史记录为 Windows 10 19045 x64、Visual Studio 18 2026 Build Tools、MSVC 19.51.36248.0（工具目录 14.51.36231）、CMake 4.3.1-msvc1、Git 2.55.0.windows.3、普通 Python 3.14.4、PowerShell 7.6.5、Node.js 24.15.0；不要把它与本次工具链混用。仓库 CMake 最低版本为 3.21，但所选版本还必须认识对应 Visual Studio 生成器。

把所选 cmake/ctest 加入当前终端 PATH，检查 `cmake --version` 和 `cmake --help` 的生成器列表。VS 检测使用 `vswhere`、`vcvarsall.bat`；本次 Community 使用 **`2022`**，独立 Build Tools 的参数为 `2022b`（本轮未另测该安装组合），历史 VS 2026 Build Tools 使用 `2026b`。依赖 Python 由 `find_dependencies.cmd` 从 `lib/windows_x64/python/313`（回退 311）检测，普通 Python 不参与编译链接。Python 3.11 的 raw-asset 测试需要独立测试环境中的 `zstandard`，本次使用 0.25.0。

## 3. 新 build、新 install

以下参数来自 `build_files/windows/parse_arguments.cmd`，采用现有开发构建的 `full + developer + with_tests` 路线：Release 配置、断言和测试启用。它不是官方 release preset，也不声称包含预编译 CUDA/HIP/oneAPI kernels。

```powershell
Set-Location $Repo
# 切换编译器/生成器不要复用旧 CMakeCache。
.\make.bat 2022 x64 full developer with_tests builddir $Build nobuild
cmake --build $Build --config Release --parallel 1 -- /p:CL_MPCount=2
if ($LASTEXITCODE -ne 0) { throw 'Native Build 失败；先检查日志，不继续 Install' }

# 先填充 CTest 在配置时记录的 Release 工作目录与运行资源。
$CTestRuntime = Join-Path $Build 'bin/Release'
cmake --install $Build --config Release --prefix $CTestRuntime
if ($LASTEXITCODE -ne 0) { throw 'CTest 运行资源安装失败' }

$Revision = (git rev-parse --short=12 HEAD).Trim()
$Candidate = Join-Path $Work "candidate-$Revision"
if (Test-Path -LiteralPath $Candidate) { throw '选择全新候选目录，不覆盖旧安装或偏好' }
cmake --install $Build --config Release --prefix $Candidate
if ($LASTEXITCODE -ne 0) { throw '独立候选安装失败' }
$Blender = Join-Path $Candidate 'blender.exe'
& $Blender --version
```

`nobuild` 仅配置。随后显式 build/install 可分别记录退出码；省略 nobuild 时，现有 `build_msbuild.cmd` 自己也会构建 INSTALL 项目。

`--parallel 1` 限制 MSBuild 项目并发，`/p:CL_MPCount=2` 同时限制项目内部的 C/C++ 编译并发。只降低前者仍可能启动多个编译进程；先控制内存峰值，再按资源余量提高并发。增量重试保留已有目标文件。

Windows 多配置缓存的默认安装前缀含 `${BUILD_TYPE}`，生成的 Release CTest 记录指向 `$Build/bin/Release`，因此安装时显式指定该前缀。只安装到 `$Candidate` 不会改写已生成的 CTest 工作目录、DLL 路径和 `--test-release-dir`。若主动定制了安装前缀，应核对并填充该缓存实际记录的路径。`$CTestRuntime` 可随构建更新，独立候选必须使用新目录。

Build 与 Install 之间保持相同源码提交和本地改动，并记录完整 SHA；存在未提交修复时同时保存 diff。源码变化后重新构建，不能沿用旧成功标记安装。

已按 CMake 源码核实：

- `source/creator/CMakeLists.txt` 整体安装 scripts，因此 `scripts/modules/rigify`、`scripts/startup/rigify_builtin.py` 和 AxisMeld 菜单/键位会随源码安装，不需要 `addon_enable`。
- 源码已无 `scripts/addons_core/rigify`；**全新**安装不会有旧插件。CMake 不主动清除旧前缀遗留文件，故不能把覆盖安装当作迁移验证。
- 双语规则只安装 `zh_HANS` MO 和 AxisMeld 两项语言清单，字体仍安装；完整包须按实际 manifest 核对，不把旧前缀的多语言残留纳入新版本。
- Windows 规则安装 `portable/README.txt`。新候选保留标记，但不带个人 userpref、startup 或 profile。
- startup 由 `source/blender/editors/datafiles/CMakeLists.txt` 的 `data_to_c_simple` 编入 exe。修改资产必须重编 native，仅复制 Python/磁盘 startup 无法更新内嵌工作区。

### 2026-09-18 原生实测记录

干净源码 `33dd3a3e591b825ea983045fbb8e4f7aeb877330` 已完成上述 VS 2022 Release Build、CTest 运行资源安装和独立新 Install，各步骤退出码为 0。新 `blender.exe` SHA256 为 `d4675f91773fae33b08c007d5bf050fbb0fbb4e036b8702aa7826c417dcc6cdc`。该 hash 标识本次产物，不要求另一机器生成相同二进制。

新安装的串行 Runtime 矩阵 **20 PASS / 0 FAIL / 0 SKIP**，含 19 项 Skin 数据测试；覆盖身份、portable、资源、factory/reset、Rigify、旧布局及旧偏好迁移。141 个 Python 资源与构建源码逐字节一致，资源指纹为 `8756d58ceded4f80175410c880a3f528f59940ed879c6f77a03d2729ddc25b16`。旧 fixture 使用已核验的官方 Blender 5.2.0 LTS（含真实 Rigify 插件）及源码基线 `18d84097` 的无 Rigging startup。

配置未找到 OptiX SDK 并禁用相应支持；可选 CUDA/HIP/oneAPI 预编译 kernels 未启用。本轮不发布新包，不将本地构建与运行成功当作跨机打包发布流水线完成；历史 stage/package 编排与私人回执仍不是新机器的依赖。新 native GUI 状态见第 5 节。

### 所选原生 CTest 与 tests/files 前置条件

测试配置为 `WITH_GTESTS=ON`、`WITH_TESTS_SINGLE_BINARY=ON`。构建测试程序并安装 `$CTestRuntime` 后，确认根仓库 LFS 已完成，第 1 节的完整性检查通过；`$Repo/tests/files` 必须含真实资产，不能只有 LFS pointer。CTest 自动传入该目录作为 `--test-assets-dir`，不会替测试补下载资源。

相关资源包括 `tests/files/asset_library/новый/blender_assets.cats.txt`，以及 `tests/files/imbuf_io/multilayer/` 下的 `108980.exr`、`124217.exr`、`101227.exr`。这些都在现有源码树中，不需额外测试包。缺失时修复 LFS 下载/checkout，不用空文件或缩小过滤范围掩盖失败。

```powershell
$CTestGroups = '^(BLI|guardedalloc|blenkernel|editor_hotbox|editor_hotbox_icons)$'
# -N 只列计划；确认正好匹配五组，不把枚举当成执行通过。
ctest --test-dir $Build -C Release -N -R $CTestGroups
ctest --test-dir $Build -C Release -j 1 -R $CTestGroups `
    --output-on-failure --no-tests=error
if ($LASTEXITCODE -ne 0) { throw '所选 native CTest 失败；保留日志后定位' }
```

保留 `$Build/Testing/Temporary/LastTest.log` 和失败列表，除组级状态外还记录 GTest 实际运行、失败及跳过数量。2026-09-18 clean 源码复测为 **5 组、1,982 项通过，0 失败、0 跳过**：`BLI` 1,656、`guardedalloc` 6、`blenkernel` 293、`editor_hotbox` 23、`editor_hotbox_icons` 4。这不是全部上游 Blender 测试结果。

本轮修复的首次编译错误位于 `editor_hotbox_tests`：`BLI_allocator.hh` 无法找到 `MEM_guardedalloc.h`。头文件存在，但 `bf::blenlib` 的 PRIVATE 依赖不会把 guardedalloc 头目录传给该测试目标。提交 `33dd3a3e591b` 在 `source/blender/editors/space_view3d/CMakeLists.txt` 为 Hotbox 测试直接声明 `bf::intern::guardedalloc`；无需扩大全局 include 路径。上述 23 项模型与 4 项图标测试验证修复，不改变热盒交互或布局。

## 4. 可移植的轻量验证

先确认当前终端没有残留的个人 `BLENDER_USER_CONFIG` / `BLENDER_USER_RESOURCES` 覆盖。品牌/portable 检查在设置隔离配置前运行：

```powershell
& "$Repo/tools/axismeld/verify_windows_build.ps1" -InstallDir $Candidate -SourceDir $Repo
python "$Repo/tests/python/axismeld_cli_identity.py" --blender $Blender
python "$Repo/tests/python/axismeld_portable_paths.py" --blender $Blender
$Audit = Join-Path $Work "audit-$Revision"
New-Item -ItemType Directory -Force $Audit | Out-Null
python "$Repo/tests/python/axismeld_rigging_catalog_test.py"
python "$Repo/tests/python/axismeld_rigging_ui_test.py"
python "$Repo/tests/python/axismeld_native_rigging_test.py"
python "$Repo/tests/python/axismeld_input_test.py"
```

不要用 `unittest discover axismeld_*.py` 把全部文件混跑：仓库包含纯 Python、Blender 内脚本、GUI runner、历史布局和依赖前置 fixture 的用例。`workspace-bar` suite 仅适用于已废弃的双排顶部栏候选，当前建模菜单使用 `modeling-viewport`。

### 默认资产与后台启动

raw-asset 使用仓库 blend parser；普通 Python 3.14 自带 `compression.zstd`，较早 Python 需在独立测试环境安装 zstandard。

```powershell
python "$Repo/tests/python/axismeld_rigging_workspace_test.py" --case raw-asset `
    --asset "$Repo/release/datafiles/startup.blend" --artifacts "$Audit/raw-asset"
$env:BLENDER_USER_CONFIG = Join-Path $Audit 'isolated-config'
$env:BLENDER_USER_SCRIPTS = Join-Path $Audit 'isolated-scripts'
New-Item -ItemType Directory -Force $env:BLENDER_USER_CONFIG, $env:BLENDER_USER_SCRIPTS | Out-Null
& $Blender --background --factory-startup --python-exit-code 1 `
    --python "$Repo/tests/python/axismeld_rigging_workspace_test.py" -- `
    --case factory --artifacts "$Audit/factory"
& $Blender --background --factory-startup --python-exit-code 1 `
    --python "$Repo/tests/python/axismeld_rigging_workspace_test.py" -- `
    --case factory-reset --artifacts "$Audit/factory-reset"
```

通过标准包括退出码、PASS 标记和 receipt。资产需保留原 11 页/场景，新 Rigging 为 OBJECT，默认活动页 Layout，每个 Workspace 有有效窗口布局关系；普通 blend 能打开不等于内嵌 factory 能启动。

| 高级 case | 实际参数与前置条件 |
| --- | --- |
| `asset` | `--asset <待查blend>`，普通文件读入 |
| `embedded-append` | `--original <无Rigging的旧startup fixture>`，内部使用原生 `<startup.blend>` sentinel |
| `append-save` | 同时提供 `--original`、`--asset` |
| `reopen` | 与前一 append-save/embedded-append 使用同一 artifacts |
| `old-file` / `no-ui` | `--original`，分别检查 Load UI true/false |
| `user-startup` | 不带 factory-startup，只在隔离 config 放旧 fixture 的 startup.blend |
| `gui-reopen` | GUI runner 自动另起后台进程，依赖刚保存的场景与 JSON |

旧 fixture 不在普通工作树中；可以取得指定历史提交 pointer 对应的原 LFS 对象，或用独立旧 Blender 制作无 Rigging 默认文件。未准备 fixture 就记录跳过，不能使用个人 startup，也不能用当前含 Rigging 的资产冒充旧文件。历史完整矩阵通过不等于换机后已复测。

### 原生 Rigify

```powershell
$RigifyAudit = Join-Path $Audit 'rigify'
foreach ($Case in 'factory', 'generate', 'reopen', 'lifecycle') {
    python "$Repo/tests/python/axismeld_rigify_builtin_test.py" `
        --blender $Blender --artifacts $RigifyAudit --case $Case
}
```

runner 自建隔离进程；generate/reopen 通过同一 artifacts 交换文件。默认 case=all **必须提供 `--legacy-blender`** 来制造真正旧版偏好，所以新机器不要直接省略 case。旧偏好迁移需另备已核验旧二进制，不是新 build 的隐式依赖。

## 5. GUI 与当前候选资源清单

`axismeld_rigging_workspace_events.py`、`axismeld_rigify_builtin_events.py` 均接收 `--blender`、`--artifacts`、`--verification`。verification 至少包含当前 exe 的 `binary_sha256` 和 `resources: [{path, sha256}]`，资源 path 以版本目录中的 scripts 开始。旧发布 exe SHA 不能验证一次新编译。

下面先比较源码/安装文件，再为**当前**候选生成清单。覆盖现有 AxisMeld/Rigify 模块及 14 个接入文件；未来增加接入点应扩展清单，不以缩小清单掩盖缺文件。

```powershell
$Verification = Join-Path $Audit 'candidate-resources.json'
@'
import hashlib, json, pathlib, sys
repo, install, output = map(pathlib.Path, sys.argv[1:])
versions = [p for p in install.iterdir() if (p / 'scripts/modules').is_dir()]
assert len(versions) == 1, 'Require one fresh versioned install'
version = versions[0]
paths = set()
for folder in ('scripts/modules/axismeld', 'scripts/modules/rigify'):
    files = list((repo / folder).rglob('*.py'))
    assert files, folder
    paths.update(p.relative_to(repo).as_posix() for p in files)
paths.update('''scripts/addons_core/bl_pkg/bl_extension_ui.py
scripts/modules/addon_utils.py
scripts/presets/keyconfig/AxisMeld_Maya_2026.py
scripts/startup/bl_operators/axismeld.py
scripts/startup/bl_ui/__init__.py
scripts/startup/bl_ui/properties_data_mesh.py
scripts/startup/bl_ui/space_axismeld_menubar.py
scripts/startup/bl_ui/space_axismeld_native_modeling.py
scripts/startup/bl_ui/space_axismeld_native_rigging.py
scripts/startup/bl_ui/space_image.py
scripts/startup/bl_ui/space_topbar.py
scripts/startup/bl_ui/space_userpref.py
scripts/startup/bl_ui/space_view3d.py
scripts/startup/rigify_builtin.py'''.splitlines())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
rows = []
for path in sorted(paths):
    assert (version / path).is_file(), path
    assert sha(repo / path) == sha(version / path), ('Stale installed resource', path)
    rows.append({'path': path, 'sha256': sha(repo / path)})
assert not (version / 'scripts/addons_core/rigify').exists(), 'Old add-on survived'
output.write_text(json.dumps({'binary_sha256': sha(install / 'blender.exe'),
                              'resources': rows}, indent=2), encoding='utf-8')
print('RESOURCE_VERIFICATION_PASS', len(rows), output)
'@ | python - $Repo $Candidate $Verification

python "$Repo/tests/python/axismeld_rigging_workspace_events.py" `
    --blender $Blender --artifacts "$Audit/rigging-gui" --verification $Verification
python "$Repo/tests/python/axismeld_rigify_builtin_events.py" `
    --blender $Blender --artifacts "$Audit/rigify-gui" --verification $Verification
python "$Repo/tests/python/axismeld_hotbox_ui_runner.py" `
    --blender $Blender --suite modeling-viewport --artifacts "$Audit/modeling-gui"
```

runner 自己另起工厂 GUI，模拟事件并隔离配置，不连接用户编辑中的窗口。需要真实图形桌面/GPU；不能给 GUI 用例加 background。当前坐标/截图回归的前置条件是 **1920×1080 桌面、默认缩放和足够大的测试窗口**；历史窗口可用区域约 1920×1017，实际尺寸受系统窗口装饰影响，应随回执记录。

2026-09-18 新 native GUI 最终为 **5 PASS / 0 FAIL / 0 SKIP**：资源验证及 Rigging、Rigify、Skin、modeling-viewport 四个 GUI 组全部通过，其中 Skin 覆盖 7 例。首轮保留了 1 项资源通过、4 项 GUI 失败的记录，原因是桌面降为 1024 宽度后窗口缩小，标签/菜单遮挡破坏前置条件；不能将这类坐标或可见性失败直接归类为权重或骨架算法错误。

复测使用临时 1920×1080 桌面，退出码为 0，`finally` 已还原原来的 1024×768 模式；最终未保留产品或 GUI 测试源码改动。后续临时调整显示模式也应保存并还原原值，不改用户持久配置。

Rigging GUI 覆盖 metarig 创建、原生绑定/Undo、Normalize/Undo、插件菜单宿主、工作区添加/重命名/删除、保存和独立重开；不证明生产蒙皮质量、第三方 Feature Set 或 Maya 专有算法完成。

## 6. 默认资产仅在批准改布局时再生成

正常编译直接用已提交 startup，不重新生成。维护工具实际入口：

```powershell
python "$Repo/tools/utils/axismeld_rigging_workspace_asset.py" `
    --blender $KnownGoodBlender --input $OriginalStartup `
    --output $NewStartup --manifest $AssetManifest
```

这些路径由本次资产任务明确选择。input 必须是无 Rigging 的原始 11 页资产，output 不存在且不同于输入。工具执行后台基线、真实 GUI 激活 Rigging→Layout、后台重开、raw DNA 审计，拒绝改变原场景/工作区。GUI 需匹配原资产 1920×1080 drawable area，会拒绝静默缩放后的输入。

不要用通用 Workspace `.copy()` 或后台仅设置 window.workspace 代替原生切换：前者有 real-user 陷阱，后者不会完成窗口布局关联。合格资产仍必须重编并实际 factory 启动验收，不能用 C++ 空指针绕过不完整数据。

## 7. 新包与既有公开包分别核验

目前没有已在另一机器验证的一键 build→stage→publish 工具。历史本机编排不作为依赖；从完整**新 install**开始。

2026-09-18 历史开发缓存为 `WITH_WINDOWS_BUNDLE_CRT=OFF`、`WITH_CYCLES_NATIVE_ONLY=ON`、`WITH_BUILDINFO=OFF`；2026-10-11 GUI 完整包已启用 CRT 打包，配置及核验流程见本文末节。面向其他机器发布时，应在独立发布 build 审查这些设置、运行时依赖、CPU/GPU支持和许可证，不能自动称为官方 Blender 等价发行版。full/release 区别以仓库 preset 为准，后者涉及额外 GPU 内核配置，不可未经验证替换。

ZIP 使用未经过个人交互的新候选，保留 DLL、blender.shared、Python、数据及 portable 标记；不能只打包 exe。去除 PDB/测试符号应在独立 staging 副本逐项记录，不改已验收原目录。

```powershell
$Zip = Join-Path $Work "AxisMeld-$Revision-windows-x64.zip"
if (Test-Path -LiteralPath $Zip) { throw '选择新的 ZIP 文件名' }
# 先确认 Windows tar --version 可用；-a 按 .zip 后缀选择格式。
$CandidateParent = Split-Path -Parent $Candidate
$CandidateLeaf = Split-Path -Leaf $Candidate
tar.exe -a -c -f $Zip -C $CandidateParent $CandidateLeaf
Get-FileHash $Zip -Algorithm SHA256
$Extracted = Join-Path $Work "extract-$Revision"
if (Test-Path -LiteralPath $Extracted) { throw '解压验收目录必须是新的' }
New-Item -ItemType Directory $Extracted | Out-Null
tar.exe -x -f $Zip -C $Extracted
$ExtractedInstall = Join-Path $Extracted $CandidateLeaf
& "$Repo/tools/axismeld/verify_windows_build.ps1" -InstallDir $ExtractedInstall -SourceDir $Repo
```

对解压目录重做源资源比较、factory 和相关行为检查，记录源码完整 SHA、子模块 pin、配置/构建日志、exe/ZIP hash 及未测项；不能仅验证压缩前候选。WITH_BUILDINFO=OFF 时 version 输出不足以追溯，须依赖外部清单。

**既有 2026.09.17 Rigging 包**的公开 pins/hash 见 [交接快照](compatibility/2026-09-17-handoff-snapshot.json)。固定发布包的只读审计：

```powershell
python "$Repo/tools/utils/axismeld_release_audit.py" `
    --archive $DownloadedReleaseZip --report "$Audit/published-release-audit.json" --repo $Repo
```

此审计需要普通 Python 3.11+。ZIP 旁必须同时放置 `<完整ZIP文件名>.sha256`（例如 `preview.zip.sha256`，下载发布资产提供的 sidecar），checkout 需保留该发布提交的 Git 历史。该工具验证固定历史包，不用于批准新编译的不同 exe。公开下载入口在 `tools/testing_site/config.json` 的 releaseUrl；不要把本机路径放进公开配置。tag 必须指向实际验收源码，Release 列明限制。新机器自行正常登录 GitHub，不复用旧聊天中的凭据。

## 8. 公开测试网页与发布顺序

### A1 的固定基线 Python 试用包

`tools/utils/axismeld_python_preview_package.py` 仅用于继承 `617986ac` 的 Python 改动，**不是 C++ 构建器**。它先核验固定 Rigging ZIP/sidecar，检查从 native 源码至 HEAD 的变化白名单，再从已提交 Git blob 读取脚本（不读脏工作树）。任何 C++、startup 或未知运行资源变化都拒绝。完整保留 DLL/运行时/许可，包内清单分别记录 Python 源码 SHA 与复用 native SHA；Git blob 为 LF，验证应使用包内清单或 Git blob，不能用 Windows CRLF checkout 的裸字节哈希代替。

```powershell
# 完成功能验证和提交，确认工作树干净；输出和sidecar均不可已存在。
python tools/utils/axismeld_python_preview_package.py --repo $Repo `
  --base-archive $DownloadedReleaseZip --output $NewPreviewZip `
  --build-id axismeld-2026.09.17-skin-weights-preview
```

仍需把新 ZIP 解压到新目录，校验资源指纹/许可，重新运行身份、factory、Skin 数据与实际 GUI/Undo 验证，才能发布下载。A1 发布时完成了独立 Windows checkout 的公开基线下载/解压/启动及行为检查；2026-09-18 的新 native 构建记录见第 3 节。固定基线 Python 打包器不适用于包含本轮 CMake 改动的源码，后续统一打包与发布验证仍需独立完成，不能据本轮结果关闭 AXM-ISS-001 的整链边界。

### 门户部署

门户源目录是 `tools/testing_site/`，运行时无 npm 构建依赖。访客状态在各自浏览器 localStorage，**不跨设备自动同步**。页面可导出 JSON 供自行转移、备份或反馈；目前没有导入功能，不能承诺换机后恢复网页勾选。私人 Sites 数据库和备注不进入公开 catalog。

```powershell
Set-Location $Repo
python tools/utils/axismeld_public_test_catalog.py --check
python tools/testing_site/tests/validate_site.py
node tools/testing_site/tests/state_check.mjs
python -m http.server 8765 --bind 127.0.0.1 --directory tools/testing_site
```

浏览器验收需独立 Playwright 开发依赖，按 [站点 README](../tools/testing_site/README.md) 设置 PLAYWRIGHT_MODULE/BROWSER_EXECUTABLE；实际入口是 `node tools/testing_site/tests/browser_check.mjs <审计目录>`。部署只需 index.html、app.mjs、styles.css、config.json、catalog.json、favicon.svg，不包含测试脚本、私人数据和安装包。

当前 checkout 没有 `.github/workflows` 自动部署流水线。Pages 分支/设置需在维护者仓库核对，不能把 push 当作网页已更新。独立 Pages 分支应使用独立工作树准备这六个文件，核对差异再提交，勿在源码工作树覆盖根目录或 force-push。

1. 完成源码/安装/解压/行为验证，更新设计、CHANGELOG、待测项，保留稳定编号和已有结果。
2. 提交并推送 `axismeld/phase-2a`，用 `git ls-remote origin refs/heads/axismeld/phase-2a` 核对远端 SHA。
3. 按本次授权发布明确源码指向的 Release、ZIP 与校验信息，成功后才更新真实 buildId/releaseUrl。
4. 发布 Pages 资源，核对公开 config/catalog/buildId、下载链接；源码、包、网页分别验证。

不要上传个人 portable、用户名路径、令牌、认证文件、私人测试站或 Autodesk/Maya 安装目录。仓库保留公开基线投影与兼容实现，参考菜单不构成分发专有安装资源的理由。

## 9. 换机仍需确认

2026-09-18 的独立 Windows 环境已完成依赖获取、全量原生构建、干净安装、所选五组 CTest、后台 Runtime 和第 5 节指定显示条件下的新 native GUI 验证。这段记录对应9月18日：当时尚未完成新产物的打包和发布；2026-10-11首批完整native已完成打包、独立解压/GUI和匿名公开下载/启动，见[GUI快照](compatibility/2026-10-11-gui-preview-snapshot.json)。历史本机打包编排尚未变成统一跨机流水线。新机器必须重新安装工具、校验依赖并运行测试，记录实际工具链、LFS 访问、显卡驱动、缩放和运行时依赖；整目录复制不能替代这些步骤。

接续时让 Codex 先读 AGENTS、交接/路线图、本页和 CHANGELOG，确认分支、远端 SHA 与未提交改动，再选择本批需求的验证。以仓库文件和新 receipt 为依据，不依赖旧聊天记忆或维护者磁盘路径。


## 2026-10-11 首批 GUI 原生构建与完整包核验（历史记录）

本批包含新的原生热盒/变换/终结回调，必须重编；9 月 17 日固定 native 的 Python overlay 打包器不适用。工具链为 VS 2026 BuildTools / MSVC 14.51.36231、CMake/CTest 4.3.1-msvc1、Windows SDK 10.0.26100.0。当前 exe SHA256 为 `793731a1ee5b4d510065ab6564d06c03c07711b65a037433f75e24f49f593912`，版本输出 `AxisMeld 0.1.0-dev (based on Blender 5.3.0 Alpha)`；最终发布源与 ZIP 指纹由本批 GUI 快照记录。

现有缓存验证后复用；另一机器按前文重新配置，不复制此机器缓存。关键配置为 `WITH_GTESTS=ON`、`WITH_TESTS_SINGLE_BINARY=OFF`、`WITH_WINDOWS_BUNDLE_CRT=ON`。将 `CMAKE_INSTALL_PREFIX` 指向测试运行资源目录，使生成的 CTest 环境也使用新运行库。只给 `cmake --install` 传 prefix 不会改写已生成的 CTest 工作目录。

```powershell
cmake -S $Repo -B $Build -DWITH_WINDOWS_BUNDLE_CRT=ON -DCMAKE_INSTALL_PREFIX="$Build/bin/Release"
cmake --build $Build --config Release --parallel 2 --target blender editor_hotbox_icons_hotbox_icons_test editor_hotbox_hotbox_model_test transform_axismeld_snap_test axismeld_hotbox_menu_test axismeld_hotbox_state_test axismeld_identity_test axismeld_transform_axis_test windowmanager_wm_operator_completion_test -- /p:CL_MPCount=4
cmake --install $Build --config Release --prefix "$Build/bin/Release"
cmake --install $Build --config Release --prefix $Candidate
ctest --test-dir $Build -C Release --output-on-failure -R '^(editor_hotbox_icons_hotbox_icons|editor_hotbox_hotbox_model|transform_axismeld_snap|axismeld_(hotbox_menu|hotbox_state|identity|transform_axis)|windowmanager_wm_operator_completion)$'
python -B tools/utils/axismeld_native_preview_audit.py --install $Candidate --repo $Repo --report "$Audit/candidate-static.json" --phase candidate
```

本次所选 8 组原生测试共 139 项通过；不是 Blender 全量测试。Build01 的头文件/trivial 初始化错误、Build02 主动停止无关测试重链、原生目录计数的旧测试失败均保留在本地回执；最终目标构建/安装和重跑结果单独记录。144 个 Python 资源与当前源码逐字节一致。

新增只读核验器 `tools/utils/axismeld_native_preview_audit.py` 不依赖旧安装、个人配置或原电脑回执。candidate 模式列出 staging 待办；staging/extract 模式强制核对已提交源码、全部文件清单、完整 license、CRT/shared manifest 中所有 DLL、portable 标记、资源指纹、startup 来源及私人文件排除。它不能仅凭静态 hash 证明 exe 由某源码编译，也不替代启动/GUI/其他机器验证。

完整包从新 candidate 复制到独立 staging；只在 staging 排除 `.pdb/.lib/.exp/.pyc/.pyo`、`__pycache__` 和 `portable/.gitignore`。补源码 `COPYING` 为 `copying.txt`，保留 `license/`、CRT、Python、数据和 `portable/README.txt`，不复制个人配置。`AxisMeld-build.json` 的字段为：

- `sourceCommit` 与 `nativeSourceCommit`：本轮最终功能提交，完整 40 位 SHA，必须一致；`source` 为对应 GitHub tree URL。
- `binarySha256`、`resources: [{path, sha256}]`：exe 与 144 个选定脚本；资源路径从 `scripts/` 开始。
- `resourceFingerprint`：`json.dumps({path: sha256}, sort_keys=True, separators=(',', ':'))` 的 UTF-8 SHA256。
- `embeddedSourceAssets`：`release/datafiles/startup.blend` 的源码 SHA256。
- `files`：除 manifest 自身外，安装根下所有文件的相对路径及 SHA256，可附 size；打包前补齐所有说明文档后再生成。

先以 `--phase staging` 核验，再 ZIP 整个 `AxisMeld-Preview` 目录。侧边 `.zip.sha256` 使用 `<小写SHA256>  <zip文件名>`。解压到另一个新目录，以 `--phase extract --archive $Zip --archive-prefix AxisMeld-Preview` 核验每个 ZIP 条目与解压文件。之后清除继承的 `BLENDER_USER_*` 覆盖，隔离验证 portable/factory，再运行真实 GUI；所有 GUI 用例见本批 [GUI 验收](compatibility/2026-10-11-gui-completion-acceptance.md)。先核验干净解压目录，再用其独立运行副本测试；不要把运行后的目录重新打包。内嵌 Python 在本次实测中忽略了 PYTHONDONTWRITEBYTECODE，启动后新增517个 .pyc；严格发行审计正确拒绝这些额外文件。逐项重算确认6497个 manifest 文件及 manifest 自身完全不变，因此这是运行缓存而非发行 ZIP 污染；保留原失败诊断与独立完整性回执。

本机配置 `WITH_BUILDINFO=OFF`、`WITH_CYCLES_NATIVE_ONLY=ON`，未提供 OptiX SDK 或可选 GPU 预编译 kernels。本包是 GUI 开发预览；渲染性能、老 CPU 和另一台机器运行仍需单独验证。源码提交与构建身份主要由发布 manifest/快照记录，不依赖本次关闭的 buildinfo。

首批历史发布 [2026.10.11 GUI preview](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-gui-preview)，功能源码/native为 `41d71f26ccf12be5addd5c3453106bfa66f8de5f`。完整ZIP为297073941字节，匿名公开下载、sidecar、独立解压与factory启动均已核对；发布数据见[可公开快照](compatibility/2026-10-11-gui-preview-snapshot.json)。首次干净配置为 Blender 键位和Layout，主动选择AxisMeld Maya 2026后进入Modeling/Rigging。

# 在现有 AxisMeld 上继续开发

当前主线先看[操作与实现索引](docs/development/2026-12-20-interaction-map.md)和[主界面与建模接手指南](docs/development/2026-12-20-workflow-guide.md)，按入口找代码、设计和[待验记录](docs/development/2026-12-19-interaction-worklist.md)。当前公开版本见 [0.1.2 交付记录](docs/compatibility/2026-12-22-0.1.2-windows.md)。[本次界面变更](docs/development/2026-12-20-interaction-index.md)按入口检索，后续试用版遵循[版本号约束](docs/development/2026-12-21-preview-version.md)。上一版见 [0.1.1 验收](docs/compatibility/2026-12-21-0.1.1-windows.md)。更早的 [RC6 整包结果](docs/compatibility/2026-12-20-windows-rc.md)和[逐项记录](docs/compatibility/2026-12-21-rc6-workflows.json)仍可查阅。旧版入口与界面差异见[升级说明](docs/compatibility/2026-12-21-selection-upgrade.md)。按实际改动增量检查，保留[历史预览](docs/compatibility/2026-12-20-interaction-preview.md)的原始边界。涉及菜单、热盒、旧工具架时，用 `python -B tools/axismeld/quickcheck.py --only axismeld_cloud_retirement_test` 核对五个退役入口与保留项。

## 进入验收阶段后

以下流程用于功能完成后的针对性验证或复现历史结果。开发中的改动先按对应用户入口记录到待验清单。

关系模块参见 [Relations](docs/compatibility/2026-12-17-relations-acceptance.md)。组件集、姿态集、独立显示、外部宿主分开验收。运行 `python -B tools/axismeld/quickcheck.py --list` 查看独立检查，按[改动范围](docs/development/2026-12-17-focused-checks.md)使用 `--only`。团队共用已验结果，真实窗口和外部图形宿主在同一台机器串行运行。

面板与动画参见[面板与动画验收](docs/compatibility/2026-12-17-panels-acceptance.md)。输入改动用上一版保存的首选项再启动新版实测。时间书签除了窗口回放，还要检查存盘数据、跨场景复制、转为姿态标记和退出释放。各组使用单独的输出目录，同机图形回放按顺序执行。

从 [axismeld/phase-2a](https://github.com/AngelHob/AxisMeld/tree/axismeld/phase-2a) 建自己的分支。仓库首页所在的 `axismeld/integration` 保留较早的代码，`gh-pages` 只部署测试页。你可以先用普通 Python 检查菜单、工具架和输入逻辑。修改原生窗口或输入分发时再准备 Windows 编译环境。

[当前进度与任务](docs/ROADMAP.md) · [已知限制](docs/CURRENT_ISSUES.md) · [六个专业的分工](docs/development/2026-12-15-team-modules.md) · [工作流验收](docs/compatibility/2026-12-17-workflow-acceptance.md) · [Studio 验收](docs/compatibility/2026-12-17-studio-acceptance.md) · [长测验收](docs/compatibility/2026-12-16-endurance-acceptance.md)

### 视窗、播放和绑定并行开发

从同一提交分工。每个模块交付设计、实现、回归用例和实测范围。独立复核时覆盖一个正常场景和一个受保护场景。共用菜单和测试目录由集成人员统一更新，保留已有编号和人工结果。

| 分工 | 主要实现 | 独立复测 |
| --- | --- | --- |
| [视图书签](docs/development/2026-12-17-view-bookmarks.md) | view_bookmarks.py、space_axismeld_view.py、space_view3d.py | axismeld_view_bookmarks.py。覆盖同名相机、视图锁与网格编辑模式撤销 |
| [播放范围](docs/development/2026-12-17-time-slider-recall.md) | space_time.py | axismeld_time_slider_events.py。覆盖打开另一工程、跨窗口和自定义按键 |
| [通道与绑定](docs/development/2026-12-17-rig-channels.md) | channel_actions.py、space_axismeld_dock.py | axismeld_rig_channel_roundtrip.py。比较同槽和异槽微调，保存后重新核对蒙皮 |

按[联合镜头](docs/development/2026-12-17-workflow-integration.md)整合，先运行 quickcheck，再用合并后的同一份程序运行三个窗口模块、后台绑定工程及 axismeld_workflow_shot.py。图形测试在本机串行，普通 Python 测试可并行。出现分歧时保留首轮失败与修复后的结果。

## 1. 拉取开发分支

从准备存放源码的父目录运行。下面使用 PowerShell 7.3+、Git、Git LFS 和 Python 3.11+。选择短、无空格、可写的路径，`AxisMeld-dev` 应为新目录。示例保留该分支完整历史，先跳过大文件下载。已有仓库先核对分支和改动，避免覆盖在做的工作。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$oldSkip = $env:GIT_LFS_SKIP_SMUDGE
try {
    $env:GIT_LFS_SKIP_SMUDGE = '1'
    git clone --single-branch --branch axismeld/phase-2a https://github.com/AngelHob/AxisMeld.git AxisMeld-dev
} finally {
    $env:GIT_LFS_SKIP_SMUDGE = $oldSkip
}
Set-Location AxisMeld-dev
git status --short --branch
git log -1 --oneline
python -B tools/axismeld/quickcheck.py
```

本批显示 `PASS: 8 standalone checks`。六组独立测试覆盖专业模块、工具架、工作区配置、专业预设、菜单集成和场景交换的文件保护，另两步校验输入快照及公开测试目录。失败时从仓库根目录重跑输出中的对应命令。无需安装 Maya、启动 Blender 或复制任何人的偏好文件。运行器不更新快照。此时尚未验证窗口、编译或真实场景转换。

<details>
<summary>只阅读文档或改 Python 时，如何减少第一次下载量</summary>

在新目录的上级运行以下命令，和上面的完整克隆任选其一。这份检出只含快速检查需要的目录，用于初步上手。准备原生构建或发布验证时请按上面的完整克隆步骤另建目录。交付脚本需要检查 Blender 基线的提交历史和完整源码。

```powershell
$oldSkip = $env:GIT_LFS_SKIP_SMUDGE
try {
    $env:GIT_LFS_SKIP_SMUDGE = '1'
    git clone --depth 1 --filter=blob:none --no-checkout --no-tags --single-branch --branch axismeld/phase-2a https://github.com/AngelHob/AxisMeld.git AxisMeld-read
    git -C AxisMeld-read sparse-checkout set --cone docs scripts/modules/axismeld scripts/modules/_bpy_internal/filesystem scripts/modules/bl_keymap_utils scripts/startup/bl_ui scripts/presets/keyconfig tests/python tools/axismeld tools/utils tools/testing_site
    git -C AxisMeld-read checkout axismeld/phase-2a
} finally {
    $env:GIT_LFS_SKIP_SMUDGE = $oldSkip
}
Set-Location AxisMeld-read
python -B tools/axismeld/quickcheck.py
```

</details>

## 2. 接一项工作

建议先读[下一批任务和完成条件](docs/ROADMAP.md)。在团队约定的地方认领一个验收编号，记录基线提交和预期结果，避免两个人同时重写共享注册表。确认快速检查通过后，在自己的工作分支修改。例如，负责 BAR-09 的开发者可以执行 `git switch -c ui/bar-09-viewport`。

| 要改的内容 | 代码入口 | 验证入口 |
| --- | --- | --- |
| 建模、UV、绑定、动画、特效、渲染 | [workflows](scripts/modules/axismeld/workflows/) 下的 modeling、uv、rigging、animation、fx、rendering。共用项在 shared | [注册与去重](tests/python/axismeld_workflows_test.py) · [菜单分发](tests/python/axismeld_menubar_integration_test.py) |
| 个人工作区与专业预设 | [保存](scripts/modules/axismeld/workspace_config.py) · [布局](scripts/modules/axismeld/workflows/workspaces.py) · [界面](scripts/startup/bl_ui/space_axismeld_workspaces.py) · [原生构造](source/blender/editors/screen/workspace_axismeld.cc) | [隔离重启](tests/python/axismeld_personal_workspaces.py) · [跨屏](tests/python/axismeld_workspace_windows.py) |
| 工具架、标题栏与独立显示 | [工具架](scripts/startup/bl_ui/space_axismeld_shelf.py)、[个人配置](scripts/modules/axismeld/shelf_config.py)、[视图栏](scripts/startup/bl_ui/space_axismeld_view.py) | [按钮事件](tests/python/axismeld_bar_controls_events.py) · [视图事件](tests/python/axismeld_viewport_strip_events.py) |
| 启动与兼容界面 | [首次启动设计](docs/development/2026-12-16-maya-startup.md) · [偏好设置](scripts/startup/bl_ui/space_userpref.py) · [切换和文件加载](scripts/startup/bl_ui/space_axismeld_layout.py) | [首次启动及重启](tests/python/axismeld_interface_startup.py) · [页签历史](tests/python/axismeld_dock_history_events.py) |
| 面板、停靠、页签和浮窗 | [布局](scripts/startup/bl_ui/space_axismeld_layout.py)、[右侧面板](scripts/startup/bl_ui/space_axismeld_dock.py)、[原生停靠接口](source/blender/editors/include/UI_axismeld_dock.hh) | [停靠事件](tests/python/axismeld_docking_events.py) · [双屏验证边界](docs/development/2026-12-15-docking-monitors.md) |
| 工具切换、键位与热盒 | [命令](scripts/modules/axismeld/commands.py)、[键位](scripts/modules/axismeld/keymap.py)、[热盒](scripts/modules/axismeld/hotbox_runtime.py)、[原生事件](source/blender/editors/space_view3d/view3d_axismeld_hotbox.cc) | [交接事件](tests/python/axismeld_tool_handoff_events.py) · [工具链](tests/python/axismeld_tool_switch_events.py) · [方向菜单约束](docs/development/2026-09-14-hotbox-reference-contract.md) |
| Maya 文件交换 | [操作入口](scripts/startup/bl_ui/space_axismeld_exchange.py)、[转换进程](scripts/modules/axismeld/exchange/) | [文件保护](tests/python/axismeld_exchange_test.py) · [实机验证](tests/python/axismeld_maya_exchange_blender.py)，需要本机已授权 Maya 和 FBX 插件 |

**第一个可复现任务**　从 [RET-04 设计](docs/development/2026-12-16-maya-startup.md)开始。解压新包，双击 `AxisMeld.exe`，直接进入 Maya。在左上角菜单 → 偏好设置 → 界面 → 显示选择 Blender 兼容界面。保存偏好并重启。用旧版工程打开，再在相同位置选择 AxisMeld (Maya)。核对工程、个人工具架和快捷键。开发安装仍用 `blender.exe`，直接运行，不附加工厂参数。

## 3. 验证自己的改动

1. 确认普通 Python 检查通过。涉及界面时，在独立安装件中复现用户操作。公开 ZIP 适合对照旧行为，测试新代码必须用已包含该改动的安装件。
2. 编译前按[构建说明](docs/BUILD_AND_DELIVERY.md#dependencies)取回根仓库 LFS 和固定版本的 Windows 库。按[独立构建步骤](docs/development/2026-12-15-reproducible-windows.md)配置并构建。需要提交运行代码后再用交付脚本核对源码身份，可先在自己的分支本地提交。无需推送即可测试。
3. 下面示例从构建产生的 `$build` 目录分别运行普通启动、页签历史与视图栏回放。每次使用新的输出目录。运行时窗口可能获得焦点，先保存手头的工程。

```powershell
$exe = Join-Path $build 'candidate/blender.exe'
$artifacts = Join-Path ([IO.Path]::GetTempPath()) ('axismeld-bar09-' + [guid]::NewGuid())
python -B tests/python/axismeld_interface_startup.py --blender $exe --output "$artifacts-startup"
python -B tests/python/axismeld_dock_history_events.py --blender $exe --output "$artifacts-history"
python -B tests/python/axismeld_viewport_strip_events.py --blender $exe --output $artifacts
```

通过时可在输出中找到 `MESH_NATIVE_MODIFIERS_PASS` 和 `AXISMELD_VIEWPORT_STRIP_PASS`。核对目录中的截图和 `run.log`。使用普通键位及其他编辑器检查是否误拦输入。实体鼠标、多显示器、第三方插件和真实资产的结果分别记录。

### 3ds Max

[发行源码](https://github.com/AngelHob/AxisMeld/commit/9fbdafa344f314bfb2f4f0de06edf144685835ef) · [独立工程与复跑方法](docs/development/2026-12-17-max-exchange.md) · [实机往返测试](tests/python/axismeld_max_exchange_blender.py)。文件选择器复用 Maya 的入口，进程启动和原生读取分别见 [max_process.py](scripts/modules/axismeld/exchange/max_process.py) 和 [max_worker.py](scripts/modules/axismeld/exchange/max_worker.py)。普通检查无需 Max 许可。实机测试先确认本机安装与授权，使用全新的输出目录，按顺序运行图形测试。

### Studio

[发行源码](https://github.com/AngelHob/AxisMeld/commit/4b59bbc1b1fd0e620770ec3b10ee537b99320d4a)与[复跑清单](docs/compatibility/2026-12-17-studio-acceptance.md)配套使用。主菜单的渲染器定义在 [rendering.py](scripts/modules/axismeld/workflows/rendering.py)。菜单采集树的 Arnold ID 仅用于兼容，不要据此判断当前引擎。调试时先用 [菜单回放](tests/python/axismeld_render_engine_events.py)检查语言和可用项，再用 [实际出图](tests/python/axismeld_render_output_events.py)验证静帧与动画。两个测试须依次运行。

### Endurance

从仓库根目录运行。对照 [Interaction](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-interaction-preview) 时使用 [Endurance 功能提交](https://github.com/AngelHob/AxisMeld/commit/0968ef00910328104e7e12048e3dc7d6b935a796)。原生事件处理和 Python 脚本必须来自同一安装件。把 `$exe` 指向完整安装或解压目录内的可执行文件。下面的窗口回放使用 Windows 私有桌面，每次使用新的输出目录。

| 复测任务 | 代码入口 | 重点检查 |
| --- | --- | --- |
| [TS-08、RD-04、RET-23 连续按键](docs/development/2026-12-16-queued-tools.md) | [工具入口](scripts/modules/axismeld/adapter.py) · [原生热盒](source/blender/editors/space_view3d/view3d_axismeld_hotbox.cc) · [面板状态](source/blender/editors/interface/interface_panel.cc) | 交错松键、Q 右划、热盒失焦、撤销重做。普通单击工具键时不生成整套热盒目录 |
| [RET-11 多浮窗](docs/development/2026-12-16-workspace-identity.md) | [工作区切换](scripts/startup/bl_ui/space_axismeld_workspaces.py) | 两个工作区各开两扇浮窗。关闭或补开 UV 的第一扇，切回常规核对每张图像、文本及位置 |
| [PR-06 连续编辑](docs/development/2026-12-16-tool-endurance.md) | [场景、编辑和采样](tests/python/axismeld_tool_endurance.py) | 对象与网格交替，检查编辑提交、取消、逐步撤销重做、保存和重开 |

```powershell
$out = Join-Path ([IO.Path]::GetTempPath()) ('axismeld-endurance-' + [guid]::NewGuid())
python -B tests/python/axismeld_queued_tools.py --blender $exe --output "$out/queued"
python -B tests/python/axismeld_workspace_identity.py --blender $exe --output "$out/windows"
python -B tests/python/axismeld_tool_endurance.py --blender $exe --output "$out/short" --seconds 30 --min-rounds 15
```

先核对每条命令的退出码和两个窗口回放的 `result.json`。需要长测时，另起一个进程连续运行以下命令。

```powershell
python -B tests/python/axismeld_tool_endurance.py --blender $exe --output "$out/continuous" --seconds 3600
```

核对 `samples.jsonl` 的进程编号、轮次和实际时长，检查各副本的 `REOPEN_PASS` 与 `summary.json`。切换观测时间含回放等待，只在同条件下比较。短测和多次启动分别记录。实测结果见[本版验收记录](docs/compatibility/2026-12-16-endurance-acceptance.md)。

图形测试请串行执行，保留每次失败和重试的输出。遇到设备错误先查[中断与复验记录](docs/compatibility/2026-12-16-endurance-risk.md)。从开发分支最新提交运行[连续建模回放](docs/development/2026-12-16-modeling-endurance.md)，按原生回车的结果核对多切割、挤出、内插与逐步撤销。该脚本随验收记录加入。

```powershell
python -B tests/python/axismeld_modeling_endurance.py --blender $exe --output "$out/modeling" --rounds 120
```

### Interaction

在最新开发分支上领取任务。重现这批预览时，用[功能提交 `67ead6efcca`](https://github.com/AngelHob/AxisMeld/commit/67ead6efccade7165492116343e9f96ccf694eba) 与 [Redock](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-redock-preview) 对照。对本批改动，先运行上面的快速检查，再从下表选择对应路径。

| 任务 | 修改入口 | 复测重点 |
| --- | --- | --- |
| [RET-18 底栏帮助](docs/development/2026-12-16-status-help.md) | [状态模板](source/blender/editors/interface/templates/interface_template_status.cc) · [高亮变化](source/blender/editors/interface/interface_handlers.cc) · [布局](scripts/startup/bl_ui/space_axismeld_layout.py) | 重新编译两个 C++ 文件并完整安装。关闭浮动提示，检查中英文、窄窗、搜索、取消和原生回退 |
| [RET-23 选择修饰键](docs/development/2026-12-16-tool-qa.md) | [预设生成器](scripts/modules/axismeld/keymap.py) · [安装版断言](tests/python/axismeld_input_blender.py) | 保留框选回放，另跑套索。对照选择集、几何、手柄、撤销及用户改键 |
| [BAR-05 工具架](docs/development/2026-12-16-shelf-qa.md) | [文件保存](scripts/modules/axismeld/shelf_config.py) · [重载与编辑](scripts/startup/bl_ui/space_axismeld_shelf.py) | 并发保存、只读、重载、重试、重开和备份 |
| [RET-10、RET-25 工作区](docs/development/2026-12-16-workspace-stability.md) | [菜单与恢复](scripts/startup/bl_ui/space_axismeld_workspaces.py) | 重复恢复、同名不同布局、带点名称和多窗口恢复 |
| [打开工程后的原生报告](docs/development/2026-12-16-open-reports.md) | [文件与窗口归属](source/blender/windowmanager/intern/wm_files.cc) · [窗口报告分发](source/blender/windowmanager/intern/wm_event_system.cc) · [窗口运行时状态](source/blender/blenkernel/BKE_wm_runtime.hh) | 对照同版和混用链接库，检查切换工作区后警告只显示一次，信息记录保留。复测从第二窗口打开、兼容模式、关闭“加载界面”和下一次正常打开 |

在仓库根目录用 PowerShell 7.3+ 运行。`$build` 沿用上面的构建目录。每项使用新路径，工作区恢复测试会有意中断专用测试进程，只处理临时合成工程。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$exe = (Resolve-Path (Join-Path $build 'candidate/blender.exe')).Path
$out = Join-Path ([IO.Path]::GetTempPath()) ('axismeld-' + [guid]::NewGuid())
python -B tests/python/axismeld_input_test.py
python -B tests/python/axismeld_tool_select.py --blender $exe --output "$out/box"
python -B tests/python/axismeld_tool_select.py --blender $exe --output "$out/lasso" --lasso
python -B tests/python/axismeld_status_help.py --blender $exe --output "$out/help"
python -B tests/python/axismeld_status_search.py --blender $exe --output "$out/search"
python -B tests/python/axismeld_shelf_events.py --blender $exe --output "$out/shelf"
python -B tests/python/axismeld_workspace_stability.py --blender $exe --output "$out/layout"
python -B tests/python/axismeld_workspace_recovery.py --blender $exe --output "$out/recovery"
python -B tests/python/axismeld_open_reports.py --blender $exe --output "$out/open-reports"
python -B tests/python/axismeld_shot_handoff.py --blender $exe --output "$out/shot" --window
```

核对每条命令的退出码和对应输出目录。[整套工程交接](docs/development/2026-12-16-shot-handoff.md)生成独立的场景、PNG 和 `summary.json`，脚本随验收记录提交。在最新开发分支运行，去掉 `--window` 可单独检查后台流程。工具架记录分步日志，其他窗口回放另有 `result.json`。保留复测前后的选择、恢复版本和缺失项。用 `$oldExe` 指向完整解压的 Redock 程序，运行 `python -B tools/axismeld/check_interface_inventory.py --previous $oldExe --blender $exe --output "$out/inventory"` 逐项比较九类注册入口。还需在界面验证实际位置和可用性，详见[验收记录](docs/compatibility/2026-12-16-interaction-acceptance.md)。

## 4. 提交给团队

- 先更新相关设计，保留旧命令 ID、原生入口、个人配置和撤销语义。新功能优先写入对应专业模块。对共享入口的改动单独说明影响范围。
- 同步 [CHANGELOG](docs/CHANGELOG.md)。验收内容变化时维护 [catalog.json](tools/testing_site/catalog.json)、[总表](docs/compatibility/2026-09-14-manual-test-ledger.md)及[索引](docs/compatibility/2026-10-12-tests-by-entry.md)。沿用编号与既有结果，自动化不能代替人工勾选。请勿用旧导出器覆盖目录。
- 提交前运行快速检查和 `git diff --cached --check`。只暂存本次相关文件。不要上传个人路径、授权数据、商业场景、偏好、构建目录或 Autodesk 文件。
- 有权限的贡献者可推送到自己的主题分支，无写权限时推送到自己的 fork。提交合并请求时把目标分支明确选为 `axismeld/phase-2a`，附基线 SHA、任务编号、复现步骤、修改前后结果、回退方式及未测范围。合并与发布由维护者处理。

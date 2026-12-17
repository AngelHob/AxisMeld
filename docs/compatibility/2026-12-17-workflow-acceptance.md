# Workflow · Windows x64 工作流验收

本批只调整编辑器、快捷键、菜单和读数。工具动作沿用 Blender 的选择、变换、动画、依赖图和渲染。隐藏的视窗读数开关仅占编辑器运行时状态。工程数据结构和 Blender 内核没有变更。原生兼容布局、原生菜单和用户改键仍可用。

## 按模块复测

| 编号 | 动作 | 证据脚本 |
|---|---|---|
| BAR-10 | [独立显示](../development/2026-12-17-view-isolation.md)书签、回退、空组、复制、保存重开、链接库保护 | axismeld_view_isolation.py |
| RET-08 | [视图书签](../development/2026-12-17-view-bookmarks.md)取景、链接相机、编辑模式撤销及重开 | axismeld_view_bookmarks.py |
| RET-08 | [过滤预设](../development/2026-12-17-viewport-presets.md)跨进程复用和过期菜单、选择锁保持 | axismeld_viewport_presets.py |
| RET-14 | [通道盒](../development/2026-12-17-channel-actions.md)选择、右键和编辑菜单、自动设帧、旋转锁、NLA、撤销和重做 | axismeld_channel_actions.py、axismeld_channel_numeric.py |
| RET-14 | [绑定保护](../development/2026-12-17-rig-channels.md)及[联合镜头](../development/2026-12-17-workflow-integration.md) | axismeld_rig_channel_roundtrip.py、axismeld_workflow_shot.py |
| RET-16 | [时间滑块](../development/2026-12-17-time-slider.md)刻度尺选区、改键、双窗口、[范围恢复](../development/2026-12-17-time-slider-recall.md)和播放端点 | axismeld_time_slider_events.py、axismeld_playback_events.py |
| MT-23 | [抬头显示](../development/2026-12-17-hud-readouts.md)菜单状态、热盒、相机、统计、时间码和双视窗 | axismeld_hud_events.py |

在源码根目录运行。使用经过验证的构建路径。每次回放分配新的证据目录，不使用个人启动文件和用户工程。私有桌面测试需要可交互的 Windows 会话。图形任务串行运行，异常后保留证据并检查[长测风险](2026-12-16-endurance-risk.md)。

```powershell
python -B tools/axismeld/quickcheck.py
if ($LASTEXITCODE) { throw 'Standalone checks failed' }
$exe = (Resolve-Path 'D:\AxisMeld\App\AxisMeld.exe').Path
$root = Join-Path $env:TEMP ('AxisMeld-Workflow-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $root | Out-Null
foreach ($case in 'view_isolation','viewport_presets','channel_actions','channel_numeric',
                   'time_slider_events','playback_events','hud_events','queued_tools',
                   'single_toolbox','viewport_status','view_bookmarks','workflow_shot') {
    python -B "tests/python/axismeld_$case.py" --blender $exe --output "$root/$case"
    if ($LASTEXITCODE) { throw $case }
}
& $exe --background --offline-mode --factory-startup --disable-autoexec --python-exit-code 1 --python tests/python/axismeld_rig_channel_roundtrip.py -- "$root/rig"
if ($LASTEXITCODE) { throw 'Rig channel roundtrip failed' }
python -B tests/python/axismeld_tool_endurance.py --blender $exe --output "$root/endurance" --seconds 180 --min-rounds 60
if ($LASTEXITCODE) { throw 'Tool endurance failed' }
```

## 验证记录

- 视图书签恢复时保留场景相机和镜头数据。编辑模式删除书签后撤销，已复现书签丢失并修复。再测原书签和单个选中顶点都恢复。直接链接和本地相机同名能区分。间接链接用真实库与替代上下文验证写入前拦截，未覆盖从全部链接路径切换到相机的过程。
- 绑定工程 25 项通过，包含自定义关键帧集、NLA 同槽与异槽、暂存主动作、采样曲线和缺失分量的锁定组。保存重开后姿态、蒙皮顶点和曲线快照一致。仅对已有曲线设帧的负例会触发预期警告。
- 另一份镜头副本在新进程中重开，联测同名取景书签与隔离组、批量自动设帧及打开时的预览恢复。保留播放头和活动渲染相机，可编辑物体写入一帧，受保护物体没有空曲线。独立时间轴用例检查跨文件、跨场景和两种恢复操作。
- 最终 21 组独立检查通过，包含 198 项 Python 单测。首轮另跑热盒、输入、菜单和建模注册相关 22 个脚本，285 项通过。两批有重叠，不能相加。键位审计检查 183 张完全保留的映射，另外对 Time Scrub 和 Dopesheet 的原有顺序及 10 条增补逐条比对。测试站保留全部 572 项编号和历史结果，五项追加复测步骤。
- 通道盒旧程序配本批界面脚本，40 项中只有两项 XYZ 全锁、W 未锁且一方关闭 4D 锁的录入对照失败。两个场景都会将 W 写为 −1，预期受保护的一方应保留 1。
- 预览范围 21 至 25，单次在 25 自动停止，往复经 25、24 返回 21，循环从 25 回到 21。三组都用实际播放回调核对帧和物体位置。单次末帧重复求值时姿态相同。
- 修复后同组 40 项均通过，包括两种 4D 锁下的 W 输入、撤销与重做。右键和标题菜单动作另测 18 项，覆盖撤销后跨对象切换、受保护曲线和 NLA 四元数。仅在选中四个可写分量时，才允许可能整组写入的设帧。
- Windows Release 编译通过。热盒原生状态 30 项和菜单 99 项通过。空格热盒窗口事件覆盖原有七方向、独立显示切换与成员增减、固定的新建书签和保存预设。实际打开弹窗并用 Esc 取消，场景没有新增书签。预设重置和删除确认另经热盒调度入口检查。
- 顶部及热盒的 16 项抬头显示均验证勾选与状态回读。实际截图检查透视、相机、中文正交、统计及双视图。对比隐藏文字时开关读数的像素结果，重新启用确认读数恢复。原有底部反馈和单列工具箱回归通过，保留原生工具栏手动展开。
- 首轮候选程序单进程连续编辑实测 181.7 秒，完成 145 轮、507 次工具交接、1014 次撤销、507 次重做、145 次取消。29 轮使用重叠按键。另起进程重开 3 份检查副本并比对状态。该时长用于本批回归，不能推断数小时制作稳定性。
- 32 个排队按键用例通过。自制 Tide07 在独立目录执行读取、七工作区操作、保存副本、后台重开校验。原镜头、关联载具库和贴图的 SHA-256 未变。这里的渲染工作区测试检查编辑器和操作入口，不涵盖整段重新出片。

```powershell
$originalProbe = $env:AXISMELD_TEST_VIEWPORT_SHOW
$env:AXISMELD_TEST_VIEWPORT_SHOW = '1'
try {
    python -B tests/python/axismeld_hotbox_ui_runner.py --blender $exe --suite menus --artifacts "$root/show"
    if ($LASTEXITCODE) { throw 'Hotbox Show' }
}
finally {
    $env:AXISMELD_TEST_VIEWPORT_SHOW = $originalProbe
}
# 将 $tide 指向独立生成的 Tide07 工程根目录
python -B tests/python/axismeld_studio_workflow.py --blender $exe --output "$root/studio" --project $tide --shot shots/Tide07.blend --include assets --include textures
if ($LASTEXITCODE) { throw 'Tide07 workflow' }
```

## 交付复查

[Workflow 生产试用版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-workflow-preview) · [构建源码 710a6b51507](https://github.com/AngelHob/AxisMeld/commit/710a6b51507efb07028fc83f5a8666a6478cee03)

- Windows x64 安装器与便携 ZIP 共用 6,559 个文件，含程序清单。解压后 Windows 标识、出厂启动和九组工具交接、连续输入及界面检查通过。生成安装器后测试损坏包、被占用文件、拒绝非目标目录、重复升级、自定义快捷方式、注册表及卸载。
- 使用独立测试注册表和中文目录，把上一版 Direct 升级到 Workflow，核对安装清单，再卸载。工具架、工作区、个人插件和工程占位文件均与原始哈希一致。仅覆盖隔离安装，未替换已有生产安装。
- [Tide07 插件流程](../development/2026-12-16-tide07-plugins.md)在本版验证 cpu、shot 和 extensions 三组，共 15 个阶段。涵盖 Rigify、FBX、glTF、SVG、几何节点实例，以及 LoopTools 和 Extra Mesh Objects 的修改与重开。验证限于生成场景和各脚本断言。FBX 和 glTF 回读各 170 个网格，164 个几何节点实例的世界矩阵最大偏差为 0。
- 便携版再次检查七个工作区、抬头显示、联合镜头、32 个按键交接场景。三份原始输入文件的 SHA-256 未改变。最终程序单进程运行 181.7 秒，完成 145 轮、507 次交接、1014 次撤销、507 次重做、145 次取消，含 29 轮按键重叠。新进程重开 3 份副本核对通过。这是短时回归。

## 仍需实机验收

使用自制工程和隔离配置，未接触使用者的生产文件。对照依据见分模块设计。当前没有逐项在 Maya 与 AxisMeld 同屏执行。物理数位板、多屏不同缩放、团队插件组合、复杂外部引用、音频同步和长时间高负载播放需在目标环境单独复核。自测不更改验收站的人工结论。安装包按 Windows x64 生产试用版交付，升级前备份工程和配置。

# 独立显示与 Maya 原生副本验收

接续 [Relations 的组件、姿态与大纲](2026-12-17-relations-acceptance.md)。本次使用新建临时工程，非客户项目。核验工具栏、交换和保存时保留 Blender 原有入口。下列验证各自只覆盖列出的场景，保留 BAR-10、BAR-12、MB-21、PR-04 和历史人工状态。

## 书签保存什么

[Maya 2026 中文帮助 · 面板菜单“显示”](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36.htm) 的“隔离选择 → 书签”写明“书签将与场景作为一个集共同保存”。[操作表格末行](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-C885C0EA-A412-4528-B387-11BF093A45CC.htm)给出保存、加载对象组的路径。Ctrl+1 切换当前视窗的独立显示。“为当前对象建立书签”将当前显示的对象保存为可复用的一组。相机、取景和时间书签各用自己的入口。

1. 使用 Windows 下的 Maya 2026.2 真实面板建立一个含 SampleC 的 Bookmark。各保存一份 .ma 和 .mb。每次新建空场景后重开，菜单能读回该书签以及已有的两组。成员、节点类型和 UUID 一致，实测重新打开时独立显示关闭。此结果不能推断所有工作区的激活状态。
2. 将两个文件导入同一个 .blend，另起进程重开。六个组保留各自的来源。将第一批的 Bookmark 改为 Hero，成员变为 SampleA 和 SampleC。第二批原样回写的 .mb 与原件逐字节一致。再将第二批改为 Other，仅含 SampleB。独立 mayapy 检查三份副本，两个格式均保持原生节点 UUID，各批次互不覆盖。
3. **窗口退出仍待核验。** 两次实际菜单观察完成后，私有 Maya 测试进程在退出时均出现启动脚本校验提示，最终超时。未确认此框，未调整设置。菜单操作和磁盘产物的独立验收可单独复核。不能记作完整的 Maya GUI 退出通过。[步骤和原始观察](../development/2026-12-17-maya-isolate-panel.md)。

## 直传边界

- 同名快速选择集与独立显示书签按角色和节点 UUID 分别处理。普通用户集占用名称时保留用户集并提示改名。新文件仅输出完整、非空且能对应原生 transform 的书签。空组、组件、嵌套组等未支持的角色保留在原文件，回写不会因本地删除而删除原组。保留 FBX 备用和既有 .max 入口。
- 仅选中对象回写要求包含所有原成员和新成员。缺少旧成员、缺少新成员或未经明确更新就出现成员身份互换时，跳过整组并提示。无其他编辑时，副本与原件逐字节相同。全场景回写提醒未绑定的空组和成员全部丢失的组。缺少旧版来源证明的工程需重新导入才能改写已有书签。
- 实测在 .ma、.mb 中分别进行原生创建、载入、改名、成员替换、回写和重新导出。真实快速集、普通集、空组和相机书签仍在。额外的 .mb 故障场景将 B 的标签转移到 C，同时新增空书签。两条警告均出现，原件与未改副本的散列一致，经显式更新后可正常回写。
- 导入需要本机对应 Maya 许可，并明确确认工程可信。测试脚本不执行场景脚本节点。已有渲染插件仍可能在 Maya 原生打开场景时自动补入默认节点。本机 MtoA 在读取真实窗口样例时建立了五个 Arnold 默认节点。不会擅自清除插件数据。专有插件、所有材质和复杂绑定未证明无损。

## 回写保护

在上一版代码的隔离工程中复现了数值 37.25 的同名用户属性消失、别名的入向和出向连接断开三种问题。Relations 构建件未公开发布。新逻辑保留数值和既有名称信息，锁定、已连接或来源不明的旧别名拒绝改写。两种格式各九项原生检查通过。额外带锁、带连接的旧版原名字符串经过两次改名和重开保持原状态。

Maya 后台常规保存可把窗口生成的布局数据从 58,633 字节改写为 69 字节。关闭写入会移除整个配置，导出全部会增写来源路径。现在只在现有文件的临时副本保存期间保护标准本地配置。保存后和重开后核对布局、时间线、属性与节点身份。真实菜单工程经回写后，布局摘要均为 `412ac8603443f461c880c9bf4ed490b16857104a99b70a234232882e0c981d7c`，未新增 exportedFrom 路径。另建 25 fps 的带引用工程，播放范围 11–47，动画范围 5–63。在两种格式中分别改本地物体名，核对引用路径、命名空间、成员、关键帧、插值和配置节点，均通过。[Maya 配置保护](../development/2026-12-18-maya-preserve-panel.md)。

## 复跑

- [原生往返及成员身份](../development/2026-12-17-isolate-exchange.md)和[验证分工](../development/2026-12-17-focused-checks.md)。核对对应提交及实际加载脚本。图形进程与 Maya 进程串行，使用全新的空输出目录，不打开工作中的工程。
- 选跑八项普通 Python 检查，其中包含 66 个单元测试和一组名称冲突检查。另有八个来源判断和九个配置回调故障测试。静态与普通 Python 检查不能替代宿主及人工验收。

~~~powershell
$exe = $env:AXISMELD_EXE
$maya = 'C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe'
$exchange = 'scripts/modules/axismeld/exchange'
$out = Join-Path $env:TEMP ("AxisMeld-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $out | Out-Null
foreach ($ext in 'ma','mb') {
    python -B tests/python/axismeld_maya_rename_guard.py --mayapy $maya --exchange $exchange --extension $ext --output "$out/aliases-$ext" --guard
    if ($LASTEXITCODE) { throw 'alias guard' }
    python -B tests/python/axismeld_maya_config_guard.py --mayapy $maya --exchange $exchange --extension $ext --output "$out/config-$ext"
    if ($LASTEXITCODE) { throw 'configuration guard' }
}
python -B tools/axismeld/quickcheck.py --only axismeld_maya_config_test axismeld_isolate_bindings_test
~~~

真实面板另按[两面板观察](../development/2026-12-17-maya-isolate-panel.md)获得 persist 输出。将 AXISMELD_PANEL_SAMPLE 指向此次生成的完整目录，保留 result.json、launcher.json 和两份场景。核对退出状态。单独运行以下跨进程验证。

~~~powershell
python -B tests/python/axismeld_isolate_checkpoint.py --created $env:AXISMELD_PANEL_SAMPLE --mayapy $maya --blender $exe --output "$out/checkpoint"
~~~

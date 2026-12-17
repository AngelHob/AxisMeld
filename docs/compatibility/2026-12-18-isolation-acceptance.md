# 独立显示与 Maya 原生副本验收

接续 [Relations 的组件、姿态与大纲](2026-12-17-relations-acceptance.md)。本次使用新建临时工程，非客户项目。核验工具栏、交换和保存时保留 Blender 原有入口。下列验证各自只覆盖列出的场景，保留 BAR-10、BAR-12、MB-21、PR-04 和历史人工状态。

## 安装件与交付核验

[Isolation Windows x64](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-isolation-preview)对应 [源码 9344405008a](https://github.com/AngelHob/AxisMeld/commit/9344405008abbd7ec5fdbb866112a9e6c38b2be6)。安装与便携包各有独立的 SHA-256 文件。

| 文件 | SHA-256 |
| --- | --- |
| AxisMeld-2026.12.18-Isolation-Setup.exe | `d0491625462bd6b6b27c9c0a61c53ec06d3376f9b17c2c582e9d4d17b1627159` |
| AxisMeld-2026.12.18-isolation-preview-windows-x64.zip | `a89be77ca00dfb625aec48afd221b6a98b981a5001c7027e9df6fda9c2b5ee2c` |
| 包内 AxisMeld.exe | `81946eb2a7b2a231724c9f7d759e196f138bc0d51fbae3324cedcb1b8607833b` |

- 安装包和便携版使用同一份含 6,584 个文件的程序清单。Windows 入口和工厂启动验证及 9 项交付窗口测试通过。解压包重开旧版单面折线工程，7 组均按原成员回选。
- 在专用用户注册项、单独中文路径下执行 Groups → Isolation，从 6,575 个程序文件升级到 6,584 个。用户工具架、工作区、插件、工程四个占位样本均保留原哈希。卸载清除对应注册项并保留样本。另测重复安装、旧布局升级、锁定、损坏包拒绝及自定义快捷方式。
- 第一次用运行过的解压目录作基准时，测量工具将 483 个 Python 缓存文件误计为安装内容。改用发布 ZIP 与清单逐一比对，重做上述升级检查。未在用户的真实安装上测试卸载。
- 匿名下载两个安装件和两个校验文件，核对全部哈希和 ZIP 完整性。测试页 572 项保留原 ID、既有手工结果和待测项。未签名，未启用 OptiX，未完成专用插件、多屏与数位板验收。

## 书签保存什么

[Maya 2026 中文帮助 · 面板菜单“显示”](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36.htm) 的“隔离选择 → 书签”写明“书签将与场景作为一个集共同保存”。[操作表格末行](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-C885C0EA-A412-4528-B387-11BF093A45CC.htm)给出保存、加载对象组的路径。Ctrl+1 切换当前视窗的独立显示。“为当前对象建立书签”将当前显示的对象保存为可复用的一组。相机、取景和时间书签各用自己的入口。

1. 使用 Windows 下的 Maya 2026.2 真实面板建立一个含 SampleC 的 Bookmark。各保存一份 .ma 和 .mb。每次新建空场景后重开，菜单能读回该书签以及已有的两组。成员、节点类型和 UUID 一致，实测重新打开时独立显示关闭。此结果不能推断所有工作区的激活状态。
2. 将两个文件导入同一个 .blend，另起进程重开。六个组保留各自的来源。将第一批的 Bookmark 改为 Hero，成员变为 SampleA 和 SampleC。第二批原样回写的 .mb 与原件逐字节一致。再将第二批改为 Other，仅含 SampleB。独立 mayapy 检查三份副本，两个格式均保持原生节点 UUID，各批次互不覆盖。
3. **窗口退出仍待核验。** 两次实际菜单观察完成后，私有 Maya 测试进程在退出时均出现启动脚本校验提示，最终超时。未确认此框，未调整设置。菜单操作和磁盘产物的独立验收可单独复核。不能记作完整的 Maya GUI 退出通过。[步骤和原始观察](../development/2026-12-17-maya-isolate-panel.md)。

## 多切割经过已有选择集

[双刀和面内折线对照](../development/2026-12-18-cut-members.md)记录原失败场景、修正、复跑和范围。Maya 2026.2 分别重开 .ma、.mb，AxisMeld 使用模拟事件在真实窗口完成切割、Q 确认、撤销重做与重开。以成员和几何分别判断。单面内折线会产生未编号的新点，读取时校验原始图和两侧继承关系，不写网格。多个独立折点链、自交与任意多步建模仍需单独验证。

## 直传边界

- 同名快速选择集与独立显示书签按角色和节点 UUID 分别处理。普通用户集占用名称时保留用户集并提示改名。新文件仅输出完整、非空且能对应原生 transform 的书签。空组、组件、嵌套组等未支持的角色保留在原文件，回写不会因本地删除而删除原组。保留 FBX 备用和既有 .max 入口。
- 仅选中对象回写要求包含所有原成员和新成员。缺少旧成员、缺少新成员或未经明确更新就出现成员身份互换时，跳过整组并提示。无其他编辑时，副本与原件逐字节相同。全场景回写提醒未绑定的空组和成员全部丢失的组。缺少旧版来源证明的工程需重新导入才能改写已有书签。
- 实测在 .ma、.mb 中分别进行原生创建、载入、改名、成员替换、回写和重新导出。真实快速集、普通集、空组和相机书签仍在。额外的 .mb 故障场景将 B 的标签转移到 C，同时新增空书签。两条警告均出现，原件与未改副本的散列一致，经显式更新后可正常回写。
- 导入需要本机对应 Maya 许可，并明确确认工程可信。测试脚本不执行场景脚本节点。已有渲染插件仍可能在 Maya 原生打开场景时自动补入默认节点。本机 MtoA 在读取真实窗口样例时建立了五个 Arnold 默认节点。不会擅自清除插件数据。专有插件、所有材质和复杂绑定未证明无损。

## 回写保护

在上一版代码的隔离工程中复现了数值 37.25 的同名用户属性消失、别名的入向和出向连接断开三种问题。Relations 构建件未公开发布。新逻辑保留数值和既有名称信息，锁定、已连接或来源不明的旧别名拒绝改写。两种格式各九项原生检查通过。额外带锁、带连接的旧版原名字符串经过两次改名和重开保持原状态。

Maya 后台常规保存可把窗口生成的布局数据从 58,633 字节改写为 69 字节。关闭写入会移除整个配置，导出全部会增写来源路径。现在只在现有文件的临时副本保存期间保护标准本地配置。保存后和重开后核对布局、时间线、属性与节点身份。真实菜单工程经回写后，布局摘要均为 `412ac8603443f461c880c9bf4ed490b16857104a99b70a234232882e0c981d7c`，未新增 exportedFrom 路径。另建 25 fps 的带引用工程，播放范围 11–47，动画范围 5–63。在两种格式中分别改本地物体名，核对引用路径、命名空间、成员、关键帧、插值和配置节点，均通过。[Maya 配置保护](../development/2026-12-18-maya-preserve-panel.md)。

## 双视窗操作

- 物体模式开启独立显示以后，进入视窗“显示 → 隔离选择 → 书签”。勾选 AB 和 BC 时显示 A、B、C。取消 AB 会留下 B、C。最后一项也取消后回到勾选前的手动显示，允许为空。旧的脚本调用仍单独载入一组。删除重建、同名替代、跨视窗弹窗和外部改组均核对身份。[临时状态及生命周期](../development/2026-12-18-isolate-interaction.md)。
- 在 AxisMeld 中用 Ctrl+1 或“查看选定对象”进入，默认加载后续新对象。可在一个面板关闭。再次开启不会补加之前创建的对象。标准新建、普通和关联复制、AxisMeld 原生直传使用[各自已确认的新增成员](../development/2026-12-18-isolate-new-objects.md)。复制移动中保留源面板可见，母操作提交后复核。Esc 可以只取消移动而留下已复制的对象。
- “自动加载选定对象”默认关闭，开启后该面板跟随当前选择，清空选择后仍处于独立显示。它优先于新对象开关。关闭跟随后保留当前显示。自动选项、勾选和手动返回记录均不代替持久的书签。切层、重开、撤销或相应会话失效时不套用旧请求。
- 原生界面、普通 Local View 和未接入的第三方新建路径沿用 Blender 的行为。通用追加、FBX、直接操作数据、占用母宏完成回调的插件，以及任意外部引用工程不在自动加载的已验证范围内。各视层的可见性、集合归属和全局选择保持原逻辑。

### 真实窗口记录

Windows 私有桌面运行，有事件模拟，未抢前台。证据路径以 viewport-20261218 为根。每行按当时的二进制分开计入。所有通过的窗口进程均得到正常退出标记。

| 批次 | 覆盖 | 结果 |
|---|---|---|
| 502709e2a4，selected01、bookmarks01、lifecycle01 | 双面板点击、加选、清空，菜单复选、空组和脚本兼容，退出重进、改组、同名替身 | 14、22、15 个状态核对通过 |
| ownership01 → ownership02、ownership03 | 初版切层后旧开关仍打开。在窗口切层和切场景时过期旧请求 | 03 在 ac33b2319f 上覆盖切层与切回、编辑模式往返、原生界面、撤销、重做 |
| ac33b2319f，new01、macro01 | 同视层不同面板的独立偏好、手动增补、改名移动、重进，父子普通复制和关联复制 | 24 个可见性状态核对通过，移动确认与 Esc 后父子和共享关系正确 |
| ac33b2319f，menus01、transfer01 | Ctrl+1 开关、热盒分发和普通菜单、英文和简体中文窗口截屏，同一个 .ma 两次真实导入 | 两处列表均显示 AB 和 BC 被勾选。第一次左侧保持 D，只有右侧新增 D.001。第二次左侧跟随选中 D.002，右侧保留两次导入 |
| policy01 → policy02，81946eb2a7 | 旧版切换新对象选项会抹掉勾选。修正后保留已有显示会话，复制和直传仍复核选项 | AB、BC 切开关后均保持勾选，逐组取消恢复 D，开启跟随后改为 A。原生热盒解析测试通过 |

输入审计覆盖 67 个有默认键的命令、69 个含别名绑定与 183 个受保护键表。变更说明保留旧目录全树校验，只允许指定行提示及已核准选项改变。人工界面、外部插件和跨物理屏幕测试仍按原编号单独记录。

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

双视窗使用同一安装件和新的测试目录。输入直传测试前需已安装并授权 Maya 2026。其余用例可以单独运行。

~~~powershell
foreach ($case in 'bookmarks','selected','lifecycle','ownership','menus','policy') {
    python -B tests/python/axismeld_isolate_interaction.py --case $case --blender $exe --output "$out/$case"
    if ($LASTEXITCODE) { throw $case }
}
python -B tests/python/axismeld_isolate_new_objects.py --blender $exe --output "$out/new"
if ($LASTEXITCODE) { throw 'new objects' }
python -B tests/python/axismeld_isolate_duplicate_move.py --blender $exe --output "$out/duplicate"
if ($LASTEXITCODE) { throw 'duplicate move' }
python -B tests/python/axismeld_isolate_interaction.py --case transfer --blender $exe --mayapy $maya --output "$out/transfer"
~~~

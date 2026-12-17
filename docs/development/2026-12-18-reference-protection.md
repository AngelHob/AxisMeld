# 原生场景的外部引用与回写

[整组回写](2026-12-18-instance-patch.md)已对原生实例与引用克隆做区分。本项处理从另一个工程文件载入的 Maya reference、Max XRef Scene 和 XRef Object。首要场景是只改本地物体或选择集后另存副本，保留外部资产、引用的加载状态和编辑，不将外部资产变成普通本地副本。不在更新时重连路径或写入外部资产。不改变 Blender 内核、FBX 和用户工作区。

## 探针

先用专门创建的可丢弃工程对照。外部库有可辨认的模型、层级和材质，主文件另有本地对象和集合。Maya 验证 .ma、.mb、多次指向同一文件、namespace、引用上的已有编辑和未加载引用。Max 需区分 File Reference、Object XRef、Scene XRef 和普通 Reference 克隆。检查能否直接枚举原生关系，打开、另存、用新进程加载后哪些身份稳定。保留原始状态、重读状态与文件哈希。原生探针结果可供直接读写验收复用，原件不得覆写。

Maya 接口见 [referenceQuery](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/referenceQuery.html)、[file](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/file.html)。Max 见 [objXRefMgr](https://help.autodesk.com/cloudhelp/2026/ENU/MAXScript-Help/files/3ds-Max-Objects-and-Interfaces/Interfaces/Core-Interfaces/Core-Interfaces-Documentation/N-O/GUID-4822E768-D5EF-44EF-89E7-5BF5404861A2.html) 和 [XRefScene](https://help.autodesk.com/cloudhelp/2022/ENU/MAXScript-Help/files/3ds-Max-Objects-and-Interfaces/Node-MAXWrapper/XRef-Objects-and-Scenes/GUID-090B28AB-5710-45BB-B324-8B6FD131A3C8.html)。具体覆盖以 2026 实机为准。

## 接入约束

- 采用外部引用清单摘要。存储在已受保护的导入清单中，不给对象来源加新字段。不得将外部路径、原始命令或资产内容带入 .blend 的来源记录与普通导出。未带引用时保持原有文件格式。不把未解析/未加载/不在路径中的文件当作已经验证的资产。
- 验证原件和依赖未被替换。只对确认在本机的普通文件读取必要信息。不得执行工程附属脚本、打开未知项目的 workspace.mel 或自动修复缺失文件。优先从宿主实际解析结果获取关系。明确报告相对路径、外部引用和无法完整验证的情况。回写遇到新旧不一致不得交付错误副本。原件的逐字节复制必须与实际保存分开验证。
- 优先本地绝对路径且能核实来源的简单工程。重复实例、相同名称、未加载、文件遗失、本地改名、同目录/异目录另存、改写引用对象、关联资产移动或变动各按能够获得的实机和模拟证据记录。保持旧文件、菜单、快捷键和已有功能。沿用 BAR-12、PR-09。

## 记录与检查位置

1. READ 报告引用时才在内部传输中携带 referenceStamp，结构为 version=1、host 为 MAYA 或 MAX、count 为引用记录总数、loaded 为加载数、verified 为是否可核实、digest 为 64 位十六进制摘要。文件内容哈希按本次检查去重，记录本身保留重复数和身份、加载、编辑、层级等宿主证据，以排序后的记录计算摘要。摘要不包含原始明文。无可靠清单的情况明确标记 verified=False。只核对宿主实际返回的本机绝对路径和支持的格式，拒绝相对、重解析点、网络或环境变量路径冒充已核实。
2. referenceStamp 仅进入已用摘要校验的隐藏导入清单。加入直接成员摘要的输入，防止旧程序在没有校验依赖时误报回写成功，不变更原来源标签的字段集合。无引用工程的摘要保持不变。依赖校验在可能降级为警告的选择集捕获之前完成。损坏的旧选择集记录不改变原有策略。
3. 显式 PATCH 在应用前、保存并重开后核对同一清单。无清单且宿主实际有引用时提示重新导入。引用本身不可编辑。加载状态未变且能证明目标身份的延迟加载文件保持延迟，不为检测而激活。拒绝无法完整验证的显式回写。纯复制仍然不启动宿主，保持逐字节相同。对已知引用明确显示依赖未重验及换目录须复查，不能把该操作说明成已检验依赖一致。
4. 外部验证仅用于这个后端在授权的工程中能实际枚举并有把握复核的场景文件引用。不包含纹理、缓存、插件运行产生的任意路径，不把未知依赖当作全部项目的验证。未改变 FBX 入口或宿主安全选项。

## 实测与已知边界

- Maya 2026.2 两种格式。Left、Right 各从同一文件引入根物体与网格，保留各自平移 -12 和 18。Dormant 独立延迟加载。首次读取发现未加载节点的 namespace 会报错。使用带副本序号的真实文件名反向确认仍为该引用节点，再查已保存名称空间，不加载外部文件。实际三个节点只加载两个。改本地 LocalPanel 名称后，在独立进程核对引用编辑、名称空间、引用 UUID、加载状态、网格、材质、变换和 LocalSet，均一致。
- Max 2026.3 同时有 XRef Scene 和 XRef Object。Scene 引用树的临时句柄在一次重开后从 4、5 变为 10、11。只按原有引用及树层级核实。Object 记录按实际源条目反查底座和本地使用者。保存并重新打开副本后，本地物体及命名集和两类引用共 10 项通过。Scene 引用不会随普通 rt.objects 一起枚举，本阶段只核实原生保留并提示当前视窗缺失。
- 三个独立项目都实际导入、保存 .blend、退出进程、独立重开。未动时不启动宿主即复制，字节与输入一致并提示依赖未重新校验。仅改本地物体名时另存副本，在原软件再次独立打开验证，外部库和原件哈希不变。
- 另用 Maya ASCII 的临时复制工程测试旧来源无凭据、只改未加载的库、只改已加载的库。主文件 SHA 不变，三个写入均拒绝。第一版负例脚本使用原库同名输出，触发已有文件保护，已修正为单独的 rejected 名称，仅重做尚未测到的两个资产变动用例。纯 Python 另覆盖清单损坏、相对路径、引用丢失、组件归属和保存后证据变化。

## 复验

在仓库根目录执行，$out 为安全的本地 ASCII 测试目录，$exe 已带本批脚本。使用独立输出，宿主串行，先生成受控样本再进行只读检查。不要将生产资产交给夹具。

```powershell
$test = "tests/python"
$exchange = "scripts/modules/axismeld/exchange"
foreach ($fmt in @("ma","mb")) {
    python -B "$test/axismeld_maya_reference_probe.py" --mayapy $maya --extension $fmt --output "$out/$fmt"
    if ($LASTEXITCODE) { throw $fmt }
    python -I -B "$test/axismeld_reference_roundtrip.py" --blender $exe --source "$out/$fmt/seed.$fmt" --output "$out/$fmt-read"
    if ($LASTEXITCODE) { throw $fmt }
    python -B "$test/axismeld_maya_reference_probe.py" --mayapy $maya --extension $fmt --output "$out/$fmt-review" --baseline "$out/$fmt" --inspect "$out/$fmt-read/changed.$fmt" --renamed
    if ($LASTEXITCODE) { throw $fmt }
}
python -I -B "$test/axismeld_reference_guards.py" --baseline "$out/ma" --output "$out/changes"
if ($LASTEXITCODE) { throw "Reference guards" }
python -I -B "$test/axismeld_max_reference_probe.py" --exchange $exchange --output "$out/max"
if ($LASTEXITCODE) { throw "Max source" }
python -I -B "$test/axismeld_reference_roundtrip.py" --blender $exe --source "$out/max/source.max" --output "$out/max-read"
if ($LASTEXITCODE) { throw "Max transfer" }
$copy = "$out/max-read/changed.max"
python -I -B "$test/axismeld_max_reference_probe.py" --exchange $exchange --output "$out/max-review" --seed "$out/max" --review $copy --sha256 ((Get-FileHash $copy).Hash)
```

多步验收可分别使用 --stage load 和 --stage patch。--replay-read 仅用于离线诊断，不可作为正式来源。

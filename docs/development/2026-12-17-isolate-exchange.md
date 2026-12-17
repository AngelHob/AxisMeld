# 独立显示书签的 Maya 原生交换

接续 [面板实测](2026-12-15-isolate-bookmarks.md)、[对象集成员](2026-12-17-isolate-members.md)和已有快速选择集直传。对象组在场景中保存，启用状态和当前显示仍归每个视窗。仅传送完整、非空、能唯一解析的 transform 组。不触发局部视图，不切换相机，不将普通 objectSet、相机书签或快速选择集互换。保留 .blend 与原生视图历史，FBX 和 .max 的能力不变。只在独立进程、工程副本上验证。

## 官方用法与边界

Maya 2026 中文帮助[面板菜单“显示”](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36.htm)在“隔离选择 → 书签”明确说明对象组作为集随场景保存。[隔离对象或组件的显示](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-C885C0EA-A412-4528-B387-11BF093A45CC.htm)表格末行给出保存和复用方法。Ctrl+1 开关当前面板的隔离，菜单中的“为当前对象建立书签”才创建命名记录。将场景中的组与面板当前开关、相机书签分别验证。官方说明还提到同一视窗可同时查看多个书签并再次点击返回，须按 Maya 2026.2 面板真实操作核对，不由后台集合行为推定。

## 交换约定

1. 复用现有 quickSetsVersion=1、quickSets 数组的来源和变更检测。独立显示使用并列可选字段 isolateSetsVersion=1、isolateSets 和读取警告 isolateSetWarnings。成员条目形如 {"id":"...","domain":"OBJECT","items":[]}，id 为对应对象标识。组字段 id、name、members、sourceName、sourceHash 含义沿用现有协议。版本缺失或未知、成员不完整、重复或非对象不能降级。不能表示的源组留在原生文件中，不创建错误子集。
2. Maya 内部只认 objectSet 的 text 字段 bookmarkModelView。复用 maya_quick_sets.read/write/verify 原有签名和回读检查。以 UUID、标记、显示名和完整成员校验旧状态。同名的不同用途允许共存，原生节点名冲突时用受验证的独立别名保存显示名。原生快速集的 gCharacterSet 行为不变。场景级普通集和默认节点不参与任何改写。重开后复核两类角色、成员和身份。
3. Blender 侧以 set_members.install/capture 既有接口返回 kind=ISOLATE 的绑定。安装从对应数组读取，捕获端的 (binding, group) 依靠 binding.kind 分流。set_members.validate 保留原有单组验证接口，隔离组另限纯对象。复用 set_origins.object_links 的令牌映射，不新增用户字段。view_isolation.edit 在 CREATE 和 UPDATE 返回新 token，UPDATE 和 DELETE 同事务更新来源。保留其他场景的共享成员。全组捕获不使用当前层可见性，不漏掉隐藏成员。导入失败回滚目录、标签、来源。正常编辑和文件交换不改当前视图。
4. 入口保持原有 quick_sets 返回值代表快速集数量，另加 isolate_sets 数量。来源清单沿用 quickSetManifest，kind 区分两类，旧记录不推测隔离书签来源。新增书签仅在确认为新协议的原生回写批次中写入，旧批次保留其原生书签。只改书签也允许写入新文件。选中回写须覆盖前后成员并集。删除本地书签不会自动删除源集。重名、缺员、跨批次、签名冲突与不支持的对象需明确报告并保留源数据。
5. 同名自定义属性按用户数据保护。修改带别名的组名前核对该字段是解析出的正确字符串，未锁定且没有任何入向、出向连接。受保护别名不删除、不重连，回写失败时不发布任何半成品。物体和材质上的 axismeldOriginalName 同样不能按名字直接删除。保留旧版中文名和同名映射，保留用户的数值、字符串和连接。变换、材质节点上已有的原名属性不再删除。只有显式改名或分离着色器确需绕开旧标签时，才在副本节点上创建独立的隐藏名称提示，绑定旧值摘要。已有提示不能安全区分时拒绝冲突。用同一工程对照旧版表现与保护结果。
6. 全场景回写时不扩大几何编辑范围。成员完全处于排除层中的已变组也要给出范围警告。缺少旧来源凭据的导入不能凭新建的书签名称匹配原件，应明确提示。
7. 界面分别显示改写的物体、快速集与独立显示书签数量。若只改组，不用“对象 0”描述成功结果。对受保护字段、来源不明、选区缺少旧或新成员等情况给出对应语言的提示。诊断文件保留原始原因码。
8. 持久化验收另取由 Maya 面板实际创建的书签工程。以该次菜单节点的 UUID 和成员为基准，将两种格式导入同一个 .blend；以新进程重开，再更新其中一个书签的成员，检查另一个同名导入的来源不受影响。用 Maya 原生重读查验副本与原件，分开记录宿主退出状态。
9. 独立验证 .ma 和 .mb 原生导入、导出、改名、成员更换、仅书签回写、同名隔离与快速集、部分选择防护、空组、普通集与相机视图。回读原件散列和真实 objectSet。每项测试分配一个执行人。已有测试只补受影响的路径。图形宿主与 Maya 进程串行。

## 原成员的身份检查

- 场景目录只存当前组的标识与成员数量。用户在界面更新书签或对象快速集后会更换组标识，原始导入标识仍由来源表保留。若标识未换而原成员 A、B 的标签实际转移成 A、C，成员数量无法证明是用户的操作。回写时核对原成员摘要，跳过这种没有经过更新的替换，提示用户核对后使用“更新”。改名、正式更新及组件拓扑传播保持原有逻辑。
- 完整回写也要报告手工新建的空书签、未绑定组的全部成员丢失。已绑定但不可用的组沿用来源保留提示。部分选择、另一批次和新建输出的范围不扩大。普通用户集与新组同名时依旧拒绝并提示换名。

## 隔离书签原生往返验收

每次只测一个格式。复用 axismeld_exchange_roundtrip.environment 及 run_private，四个独立进程串行，共用本次新目录下的合成工程。仅 Windows、Maya 2026.2、已安装本轮脚本的独立 AxisMeld 副本。参数不接收现有工程。禁止并行运行，结果目录必须尚不存在。

1. 在独立 mayapy 中建立三个立方体 A、B、C。Studio 书签含 A、B，Finish 快速集含 B，另保留普通集、空书签及透视相机书签。记录真实节点 UUID、角色、成员。
2. 在后台 AxisMeld 导入，空书签必须报告并跳过。将 Studio 更新为 A、C，再改名为 Finish。仅选 A、C 会遗漏退出的 B，仅选 A、B 会遗漏加入的 C，两次均需明确报告 PARTIAL_SELECTION，目标逐字节等同原件。全选回写只修改一个书签，节点与快速集修改数均为零。再创建 Extra 书签，从同一场景走全新导出。
3. 在另一后台进程分别重新导入回写件和新导出件。核对两种角色同名、成员不同，计数分开，旧标签没有残留。
4. 在独立 mayapy 直接查询源文件和各成品，不调用交换层读取函数。检查 text、完整成员、别名字段和节点 UUID。回写保留原 UUID、普通集、空组、相机书签及其连接。新导出只要求匹配可表示的组，不要求复制源 UUID。原件、每个产物自生成后均逐阶段验证 SHA-256。

进入仓库根目录，设置 `$env:AXISMELD_EXE`。两种格式分开串行执行。重测时使用新的输出目录。

~~~powershell
$qa = 'tests/python'
$exe = $env:AXISMELD_EXE
$out = Join-Path $env:TEMP ("AxisMeld-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $out | Out-Null
$maya = 'C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe'
python -B "$qa/axismeld_isolate_exchange.py" --blender $exe --mayapy $maya --extension ma --output "$out/round-ma"
python -B "$qa/axismeld_isolate_exchange.py" --blender $exe --mayapy $maya --extension mb --output "$out/round-mb"
~~~

结果以 result.json 的 passed、各阶段 checks.json 和 events.log 为准。覆盖磁盘上的原生数据与实际直传，不验证面板菜单或相机交互。

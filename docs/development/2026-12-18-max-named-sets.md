# 3ds Max 命名选择集与公共集合

前置参考为[原生直传](2026-12-17-direct-scenes.md)、[快速选择集的来源](2026-12-17-quick-set-exchange.md)与[书签保护](2026-12-17-isolate-exchange.md)。[3ds Max 2026 操作说明](https://help.autodesk.com/view/3DSMAX/2026/ENU/?guid=GUID-FA41FB43-9DE3-4003-ACEA-1D664DF71A94)区分物体层级与子物体层级。[原生 selectionSets 接口](https://help.autodesk.com/cloudhelp/2026/ENU/MAXScript-Help/files/MAXScript-Language-Reference/Collections/Collection-Types/GUID-90C7FC22-30E6-4465-B199-9FF98B275751.html)可读写原生命名集。先核对最常用的物体层级。范围仅限新工程及明确授权的可信源文件另存副本。禁止连接、保存或关闭任何用户运行中的软件。

## 目标与分工

1. 独立 3ds Max 隔离工程先验证句柄、大小写敏感性、中文、重名物体、重叠成员、空集、成员替换与原位改名，保存后重开记录。禁止把任何名称拼成可执行代码，采用 pymxs 或固定函数加数据参数。使用已安装的原生 3ds Max 与现有 private desktop、独立的配置和目录。没有授权或安全确认时保留失败，不代答。
2. 读取和输出使用已有 quickSetsVersion=1、quickSets。每个成员只有 id、domain='OBJECT' 和 items=[]，id 是直传物体键。成员按 id 字符串排序且唯一。原生读取以完整组为单位，取 sourceName 原名，sourceHash 为排序成员的 direct.fingerprint，id 由原名和按宿主原始顺序排列的成员句柄的规范摘要生成，加 max-set: 前缀。这是与原文件摘要、批次共同使用的身份凭据，不承诺 Max 提供独立组 UUID。原始顺序另留在宿主，未修改的列表不得按显示名或字典重新排列。子物体命名集、组件、姿态、独立显示、缺员、跨场景、不确定的引用和名称冲突不转换，保留源数据，提示具体跳过原因。
3. AxisMeld 侧只复用已有 quick_sets、set_members、set_bindings、set_origins 的身份与警告。无组的旧 Max 导入若缺来源记录，禁止推断覆盖。只加载变动组并按原有选择范围处理，增删成员时新旧涉及的物体必须都在本次范围。无实际变更仍逐字节复制，场景改变也应保护未触及原组。新增组必须完整且无冲突。现有菜单、搜索、工具架、快捷键、Maya 两类组、FBX 和信任控制不改变。
4. Max 宿主在写入前核对全部原生组的原名和物体句柄。拒绝按名称替换未绑定同名组。不使用删除全组再重建的方式，不为导出临时改动当前选择。无法无歧义改名时先保护原件并记录限制。只改组时也可启动宿主。另存后立即在独立场景重开并逐组检查所有原有和新建的名称、成员、数量和相关节点。无法保证完整性的写入中止，避免输出半成品。
5. 独立测试中先建三个以上不同物体和重叠组。覆盖中文、空格、场景副本、选择性回写、完整回写、仅改组、名称冲突、导入 .blend 重开、无变更原文件哈希和有变更的 Max 端原生重开。现有 Maya 交换和旧版无组主路径保留，单独验证。真实宿主由整合者安排串行执行，结果分开记录。

## 文件边界

- Max 端证据和变更适配使用 max_named_sets.py，从 max_direct.py 调用。将脚本和现有 max_direct.py 一起送入隔离目录，复用现有 max_process。文件、信任、版本、备份和宿主选择沿用 direct.py 规则。
- AxisMeld 侧只改 exchange/native_scene.py、set_bindings.py、set_members.py、direct.py 和必要的分发文件。不得把 Maya 的组件类型或书签送到 Max。未核实的外部组不能冒名回写。保护导入事务和已受保护的系统层，禁止修改原件。旧接口的缺省值遵循当前 Maya 的规则。

## 原生实测与收紧规则

在独立 Max 2026.3 进程的 probe01 中，getNumNamedSelSets 和 getNamedSelSetName、getNamedSelSetItemCount、getNamedSelSetItem 两层索引均从 1 开始。通过固定文本函数给 selectionSets[名称] 赋节点数组、给组名赋新字符串会保持原位。含中文、空格、引号、物体同名和重叠成员的文件保存重开正确。M_Core 与 m_core 可并存。重命名为已存在的 T_Right 可生成两个 T_Right，检查时甚至两组都读成同一份成员，必须写入前阻止。在空组上同名赋值可能直接覆盖，空组照常保留并占用名称。

探针中空白场景重开 seed 后，当前选择从 Sentinel 变成空。整个范围的 stable_selection 因此为假。写入命名集的前后另行检查实际选择，不主张文件重开时保留当前选择。直接把组 as array 的探测抛异常，产品路径采用上述原生索引接口。原生件未做改动时依然只复制文件。

编辑命名集时保持未删成员的宿主顺序，在末尾补入新增成员。改名与替换前先建立全量计划，不允许第二个请求占用已有或本次已预留名称。原生初始状态与计划不符、写后状态不符或保存重开后不符均不发布目标文件。已有同名重复组不能证明身份，不允许对该组写入。

Max 物体以唯一节点为准，两个普通本地节点共用网格时不以网格的使用者数量拒绝物体组。重复节点映射、生成的实例与组件仍拒绝。Maya 的实例限制不变。原始令牌仍在、来源链接却丢失或冲突时，公共路径不允许将该组当成新组写入，包括只改名称的情况。已更换令牌且来源也丢失时，无法单凭名称还原身份。

## 原生命名冲突与引用的验收设计

碰到同名原组时，名称访问和按索引访问须分开验证。对改名前、改名后及独立重开用 getNamedSelSetItem 逐个读取原生句柄。仅当别的组可被完整验证时允许不相关的写入。同名组不导入也不改写。记录大小写变体和空组的占名规则。若某成员节点已失效或实际宿主身份不一致，则读取警告并跳过该组，无法验证全部原生状态时不另存修改过的场景。正常写入独立核对原始组顺序、未变组成员顺序、改名组原位置和新增组内容。

## 现有面板文案

原有导入、导出、回写和 FBX 位置不变，不增加菜单或控件。原生 Max 完成提示采用“命名选择集”和英文 Named Selection Sets。显示跳过未支持组件、姿态、独立显示、空集、引用、不完整及同名来源的原因，保留名称里的括号、引号及中英文。避免向中文用户只显示错误码。Maya 的快速选择集与独立显示分别计数，Maya 中文、英文提示和旧脚本的返回值保持兼容。

## 已有项目的兼容与性能

复用上一轮本机自制 Tide07 的 94 帧直传结果。将旧版本保存的不含 Max 组目录的 returned.blend 作为只读输入，检查 170 个网格与来源。新建本地组时禁止无依据覆盖，回写保持逐字节一致且报告原因。再从同一可信无组 .max 文件读取，新版显式空目录可区分。在其中创建三个重叠物体组，包括全部 170 个节点、间隔成员与中文标签，另存组改动副本并用独立 AxisMeld 进程重读。核对全部成员句柄、网格、逐面 UV、材质和对象变换，记录原始文件哈希与性能。保持相机、贴图、工程目录、插件、用户原始设置和真实会话不变。本项只测该帧及原生直传。

## 大场景耗时与超时诊断

旧 .blend 的原样回写成功，新版首次读取 Tide07 的 Max 进程 180 秒超时。Max 自身日志表明完成文件加载，未产出场景数据。超时不能单独证明授权有问题。独立只读追踪从相同文件取得全部 170 个节点，启动及读回约 72 秒，其中编辑法线上下文的开销突出。原生组读取只占约 0.03 秒。对照 [pymxs 的 redraw 上下文](https://help.autodesk.com/view/MAXDEV/2026/ENU/?guid=MAXDEV_Python_using_pymxs_pymxs_module_html)，仅在隔离的 Max 读进程中测量临时关闭视窗重绘的影响。必须保持完整传输数据逐项一致，绝不关闭法线读取或改写用户窗口。仅在确实缩短时间或排除故障且数据一致时采用。

为超时增加可定位的阶段信息。诊断仅限作业私有目录，使用固定阶段、当前数量与总数，无名称或路径。不改变原生应用授权、安全策略、180 秒默认超时与原件保护。未到达宿主脚本时保留检查启动或授权的提示。已进入数据处理时明确阶段，避免误报为许可证问题。

按 [Edit Normals 的 node 参数](https://help.autodesk.com/cloudhelp/2026/ENU/MAXScript-Help/files/3ds-Max-Objects-and-Interfaces/Modifier-MAXWrapper-and/Modifier-and-SpacewarpModifier/Modifiers/Mesh-Editing/GUID-9F33B780-7A98-4638-BD00-A1725FA1DB70.html)测量共享只读法线上下文。先抓完整几何，只在独立测试进程内对普通、无修改器、非引用、非实例的 Editable Poly 试用同一临时修改器。调用时显式传各 node，退场后确认各节点原修改器栈已恢复。不可用时在清理完成后沿用逐个读取。临时修改器不写入 .max，原有写入、蒙皮、动画、引用和实例仍按旧路径。对照要求全量 170 个网格的所有传输值（含角法线、贴图与动画）和原始逐个读取一致，原件字节无变化。以实际数据决定是否采用，记录相同安装与硬件下各步骤观察值，避免用单次耗时承诺性能。

## 实测与复跑

- Max 2026.3 原生索引的核验纠正了按名称枚举得到的结果。两份 T_Right 按名称迭代都返回 2、3、1。使用索引则分别得到 2、3、1 和 3、2。保存、重开、另改无关组再重开，原顺序和各自成员始终正确。AxisMeld 仅显示另三组，警告空组和同名组，副本仍完整保留它们。在两个 Twin 中只改第二个物体的名称，同时更换 A_Left 的成员和名称。Max 独立重开核对句柄、节点名称、变换和六组全部有序成员。
- 新建 4 个对象、4 个重叠组。导入相同文件两次，保存并另起进程打开 .blend。成员更新、改名及新建共写入 3 组，Max 独立读取最终全部 5 组，顺序及成员正确。无改动、缺旧成员、缺新成员、仅另一批、删除后新建同名这 5 份输出均与原件逐字节相同。删除仅影响当前工程内的选择集，回写未授权删除原系统组。
- Tide07 单帧的 170 个网格共 39,224 个点、36,054 个面和 149,928 个面角。原先导入的 .blend 缺少来源目录，尝试添加组会明确提示并生成原样副本。新版导入原始 .max，在含 170、57、9 个对象的三组间保留重叠和中文名称。新进程重读后，全部成员 ID、顶点、面角顺序、面索引、法线、UV、变换、材质槽、基础色与贴图尺寸均匹配。后两阶段分别约 52、30 秒，数值包含启动和读写，不能代表其他工程。
- 一次超时后独立比较同一可信原件。逐个法线上下文 71.99 秒，只关重绘 70.52 秒。分批时显式调用 setCurrentObject 会将 32 个节点的上下文缩减为 1 个，第二个节点即失败。改用共同修改面板、每次带 node 参数后 26.63 秒，三次成功读取产生的传输内容完全相同，SHA-256 为 `d361f8d7d97a67e6868fc4fa563f80cd3d1720bcb968bf65586b95a69c26a7aa`。只对符合条件的节点尝试每批 32 个，取不到完整上下文时先清理再逐个读取。无法还原修改器栈则放弃此次转换。超时只显示验证过的阶段和数量。没有证据把首次超时归因于授权、重绘、法线或显卡。
- 原有 .max 直传样本的 13 帧变换、父级、相机、网格、双 UV、灯光和逐对象回写均通过。原样副本哈希一致，仅灯光和整场两份副本独立重开。超范围关键帧、无授权输入、原件变化、换父级及未支持的法线改动按原有规则拒绝。7 组整合纯测共 77 项通过。另有 8 项 Max 端、12 项桥接与 4 项法线读取的独立纯测，分别按涉及的模块运行。
- 仅按完整物体映射。子物体组、真实外部引用、第三方拓扑修改器和渲染等价性尚未完成生产验证。依赖本机已授权的 3ds Max，以操作员明确指定的可信工程为准。不要覆盖原始场景。保护的索引和测试边界沿用 BAR-12 与 PR-09。

在 Windows 确认本机 3ds Max 和独立安装的 AxisMeld，以下 $out 为全新目录前缀，$exe 为 AxisMeld.exe。

~~~powershell
python -B tests/python/axismeld_max_named_probe.py --output "$out/probe"
if ($LASTEXITCODE) { throw 'probe' }
python -B tests/python/axismeld_max_named_roundtrip.py --blender $exe --output "$out/roundtrip"
if ($LASTEXITCODE) { throw 'roundtrip' }
python -B tests/python/axismeld_max_named_roundtrip.py --blender $exe --output "$out/collision" --collision-fixture "$out/probe"
if ($LASTEXITCODE) { throw 'collision' }
~~~

若保留[旧的 Tide07 直传样本](2026-12-17-direct-scenes.md)，可用下式做升级对照。$source 为旧版直传生成的 94 帧 .max，$legacy 是仍与该原件绑定的 returned.blend。仅在上述受信任样本上运行。

~~~powershell
python -B tests/python/axismeld_max_named_tide.py --blender $exe --output "$out/tide" --source $source --legacy $legacy
~~~

纯测用 python -B tools/axismeld/quickcheck.py --only axismeld_max_named_sets_test axismeld_max_quick_sets_test axismeld_max_read_test axismeld_exchange_ui_test axismeld_exchange_test。实机项目应另留输入原件、版本和完整日志，避免分享含本地路径的 .blend。

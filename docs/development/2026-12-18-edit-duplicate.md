# 编辑网格内复制时的组件集

[物体复制](2026-12-18-duplicate-identity.md)解决的是多个 Object 的身份。根据[建模动作历史对照](2026-12-17-component-modeling.md)，网格内部复制仍可能产生同一身份的多个顶点，留下无法回选的组件集。当前 AxisMeld 的 Ctrl+D 与编辑网格内的复制面都会走 Blender 的 mesh.duplicate，移动复制的宏也复用此路径。

先核对 Maya 2026.2 已安装的命令、菜单和实际选择集结果。将复制整个变换、复制面、提取面、Maya 对点边选区的处理区分开。没有可比证据时不推测、保留原命令和限制。保留 Blender 内核、物体关系、原有快捷键和用户属性。不直接改一般 Duplicate 或镜像推断。目标是对有明确原件到副本映射的编辑器操作，在复制动作内维持可证明的选择集成员。没有操作记录的同位置、镜像、脚本伪同名层继续保守拒绝。正式写入策略等待对照结果。

优先关注真实 UI 复制和重复移动、相邻面与断开的岛、复制另一岛时未被编辑集合仍可回选、跨 UV 缝、原有边界/三角形/非规则多边形、撤销和保存重开。先采一份现版本失败实例，再作针对性核验。不要并行启动宿主。不把未选择的用户副本静默加入来源回写。沿用 M3-07 与 MB-21。

## 命令与观测

Maya 2026.2 内置 hotkeySetup.mel、namedCommandSetup.mel、defaultRunTimeCommands.mel 和 performDuplicate.mel 将默认 Ctrl+D 交给 duplicate -rr。编辑网格里的 Duplicate Face 与 Extract Face 进入 performPolyChipOff.mel，分别用 polyChipOff 的 dup 开或关，默认还在后续调用 polySeparate -rs 1。见 [polyChipOff](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/polyChipOff.html) 和 [polySeparate](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/polySeparate.html)。命令输入对照不能代替真实面板点击。

在独立四格平面上，分别只选一个点、边、面调用 duplicate -rr，三者均生成第二个完整平面。六个组件组均有两份成员。另选相邻两面，polyChipOff 复制阶段由 4 面变 6 面，选中区域的点、边、面和边界成员各多一份，远端未动。提取阶段面数 4，边界共用点边分成两份。调用 polySeparate -rs 1 后本例的可见面数为 4 和 2，其他中间体也出现在原生组内。首轮对照程序假定有两个可见输出而中止，已将可见与中间状态分开记录，后两例单独验证。五例分别存为 .ma 重开均一致。不能将分离阶段解释为所有输入都留两个可见输出。

AxisMeld 现有编辑器中复制面留在同一个 Mesh。本批以复制面分离前的成员规则为准，保留原生复制点、边、面命令、快捷键及移动宏的当前对象范围。点或线边单独复制时沿用成员随新元素复制的规则，属于兼容处理。现版双岛 7 组在单面、相邻面、另一岛、边、点 5 个场景重进编辑均 TOPOLOGY，包含远端没有编辑的组。

## 编辑器内的事务

1. 仅在 MESH_OT_duplicate 内接入。操作前按实际编辑物体解析有效成员；完成后利用 BMesh duplicate 返回的双向映射，重建原件和对应副本的索引。索引重排时用真实地址和域证明。只传递改号或有副本的索引，验证覆盖、范围和唯一性。禁止由坐标、同名、选择位或基础图层值猜测。资料不足时保留原生操作和保护性提示。空目录原样跳过，无持久指针和全局监听。
2. 保留逻辑令牌、名称、角色、来源和对象复制记录。可选的 storage 字段是当前网格上的底层证据令牌，仅在确有复制且完整重建后出现；不出现即为旧格式。用户可见组身份不变，其他网格不需随之改写。未能完整识别的旧组、外来同名层和不可写或未选中的其它用户都不能随意改写。
3. 先在现有网格上为有效组准备新的证据，校验后同时替换参与者目录，再清理已经没有任何用户的旧证据。任何组失败则撤销已暂存的新增层，保留旧记录与原生几何，提示用户。保留选择历史、活动属性、其它自定义数据、UV、材质、法线和撤销重做。没有登记来源的 API 克隆以及镜像仍按旧规则处理。
4. 接口约定由 axismeld.component_duplicate.prepare(obj) 返回临时 JSON 字符串，None 表示没有目录，空串表示有目录但无法安全处理。完成后调用 finish(obj, snapshot, points, edges, faces)，三个扁平整数列表中每三项分别为原元素旧索引、该元素新索引、副本新索引（-1 表示没有）。没有列出的旧元素按原索引且没有副本处理。返回 True 代表验收完整。全程随编辑器动作同步处理，任何异常不能取消原生网格操作。


## 删除保护与撤销

- 带 storage 的新记录必须同时有 binding，校验逻辑令牌、物理令牌、证据摘要、来源层和见证。目录键或 JSON 内部字段重复时拒绝。更改目录时若旧证据失效，不能因为同名就清理另一份用户属性。重建时使用复制前解析过的旧记录，移除已经没有其他目录使用、且属于本次编辑的旧证据。旧版无 storage 的记录继续按原有规则处理。
- 单独调用 mesh.duplicate 和 duplicate_move 宏的撤销边界要分开验证。普通 Ctrl+D 在宿主中必须只撤销这一步，保留此前已建的选择集。宏仍由其外层统一记录。取消移动时核对原生留下的几何和对应成员，不能额外插入撤销步骤。

## 连续使用的开销

10,000 点、6 组、只复制两个相邻面，初版连续三轮分别用时 538、544、525 毫秒。随主机负载浮动，不代表目标性能。单独诊断中每次复制进行了 18 次岛连通性遍历、18 次点身份读取、6 次网格签名计算。优先复用同次事务中同一份已校验底座的结果。复制前读、复制后构建和最终回读三个阶段分离。按物理 owner、总数和形状核对，岛、拓扑签名和见证值不一致时仍拒绝。点边面成员、本组边界、目录绑定和最终验收各自保留。不缓存可被新增属性层作废的 BMesh 元素或图层指针。不在多个操作、撤销或文件之间留下全局缓存。验收保留原始耗时与新数据，不用 cProfile 的用时作为正式计时。

## 同一个 Mesh 上的不同目录

同一份网格可以由两个对象共用，用户还可以在单选时只给其中一个对象增加组。复制时不要求两个已选用户的目录完全相同。对本次选中的、可见可写的网格用户按逻辑令牌取并集，每个令牌只解析一次。只改写原来已有该行的目录，不给其他物体补组，空目录继续为空。不同令牌不能指向同一份组专有令牌。重复令牌要求槽位、组名、证据和角色完全相符，仅允许每个已登记实例有不同 copy。持有目录但未选的用户、库链接、覆盖项、未知记录和无来源的歧义仍不重写。

## 结果、复跑和限制

验证使用 Windows 的隔离工程、私有窗口和串行宿主。程序从 Assembly 交付后的源码构建，测试版 AxisMeld.exe 的 SHA-256 为 `9dbfc47bd2d9a2e35d6e4506ea6a68178fa5f91553dabc3b5e3e18c2964886a7`。证据文件与原生工程留在验收目录，不随源码发布。

- before01 只记录一次，旧数据用 axismeld_mesh_duplicate_observed.py --baseline 重读。控制组 35/35，复制、移动、重入 35/35 全部拒绝。strict02 逐个对比单面、相邻面、另一岛、边、点的原件与副本。5 种情况各 7 组，重合、移动、重进编辑和保存重开均为 35/35。实际回选、拓扑、用户属性、活动属性、缝和面角 UV 均核对。
- gui-before01 的 Ctrl+D 新增面后组失效，Ctrl+Z 退到了更早的单点选择。MESH_OT_duplicate 没有声明自己的撤销步骤，已补 OPTYPE_UNDO。ui02 的 23 个状态通过。涵盖 Ctrl+D、Ctrl+Z、Shift+Z、宏移动的确认与 Esc、改名、更新、删除、共享用户中的空目录及撤销重做。几何、选区历史、对象与网格用户数、证据层和实际组成员均核对，无前台抢占。
- after01 在测试中短暂持有了已释放包装器的面，修正夹具后续用同一 BMesh。after03 记录 57 个检查点，包含跨对象组、重复复制后只细分最后一份、两个相反次序的中心合并与重新链接后拒绝错配。legacy-evidence02 创建、重开通过。legacy-replacement 24 个情形全部符合预期，错误替换被接受 0 次。
- 同机同样的 10,000 点与 6 组，复用共同底座后 3 次约 148、145、149 毫秒。诊断前后中位数从 538 降至 148 毫秒。100,000 点 6 组为 1,359 和 1,435 毫秒，仍需降低停顿。保持 5 层，无逐次累积。不要将小网格的速度用于估算整个工程。
- 运行 `python -B tools/axismeld/quickcheck.py --only axismeld_component_duplicate_test axismeld_duplicate_identity_test axismeld_quick_sets_test` 通过 37 项。额外核对 axismeld_set_management_test 时发现原有独立显示旧名称读取问题，单独跟踪，不计入通过项。

复跑可使用 tests/python 下的 axismeld_edit_duplicate_window.py --blender <程序> --output <新目录>，旧版加 --observe。后台模式需独立 AXISMELD_TEST_ROOT 和配置，参照 axismeld_test_environment.py，依次用 --background --factory-startup --offline-mode --disable-autoexec --python-exit-code 1 --python <程序脚本>，在 -- 后附加对应参数。axismeld_mesh_duplicate_observed.py 带 --verify，axismeld_after_duplicate.py 默认两条路径，axismeld_duplicate_cost.py 可带 --width 400 --height 250 --rounds 2。原生 Maya 命令的 axismeld_maya_face_duplicate.py 用 --mayapy <程序> --output <新目录>。窗口按键与数据命令单列。

此功能只覆盖明确的编辑器复制。旧版已丢失映射的工程不推测修复。保存新 storage 记录后旧版仍可读取几何，但可能无法回选对应组。请保留原工程。回写原件仍要求拓扑不变。
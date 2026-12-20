# AxisMeld 当前问题与验收边界

## 2026-12-21 · RC6 试生产范围

- [73 项主流程与 9 项补充](compatibility/2026-12-20-windows-rc.md)均有通过依据，RC6 完成四项长会话、安装和旧版升级。该结论适用于本轮 Windows 受测范围。旧版菜单与当前操作的差异见[升级清单](compatibility/2026-12-21-selection-upgrade.md)。
- 一小时首尾五分钟进程私有提交中位数增加约 79 MiB，多次压缩写入后增幅收窄。继续观察大型工程长时间编辑和保存。驱动 621.47 本轮未见相应事件，仍保留[此前蓝屏记录](compatibility/2026-12-16-endurance-risk.md)。
- Maya 布局保存会清除带 UV 的可写本地网格接缝，隐藏与共享网格也受影响。先保留原件。实体笔、输入法候选、混合 DPI 与拔插、CUDA / OptiX、其他第三方插件及用户工程需在相应条件下确认。Maya、Max 原生格式和专业模块深度流程另排。

## 2026-12-20 · 主界面与建模交互开发线

- R912 及以前的分离菜单可能让原生动作无法撤销。从 R917 独立预览开始，使用工具自身的撤销，松开空格后更新分离菜单的可用状态。已验证立方体与单顶点微移、分离菜单的参数格和原窗口工具架。其他工程状态仍需按入口检查。

- [操作与实现索引](development/2026-12-20-interaction-map.md)将菜单、键位和建模的共用入口关联到设计。[交互预览实测记录](compatibility/2026-12-20-interaction-preview.md)列出已运行路径及未验边界。首版主界面、交互和建模的菜单已接通，部分工程状态和硬件组合尚待验证。

- [交互开发说明](development/2026-12-20-workflow-guide.md)按模块区分当前源码、历史窗口和待验场景。R17 在默认配置下有 Shift＋右键目录被拒绝、返回中心误入焊接的问题。在 R18 后的开发宿主中，菜单加载、退回中心和改选已通过。R897 修复右栏折叠后立即退出时的重复释放，普通与内存检查模式均正常退出。
- 物体或编辑网格 Ctrl+D 的默认入口已调整为复制完整物体。原位组件复制保留在编辑网格菜单。多切割中的复制保留切割前几何，Q 后只在原物体提交。下方 Selection 记录描述旧版快捷键。
- 移除五项依赖 Autodesk 云服务的命令及空分组。旧工具架会过滤退役入口，首次实际编辑后保留备份。四项肌肉和 MotionMaker 保灰，详情见[范围说明](development/2026-12-20-cloudretire.md)。
- Maya 布局保存时会清除有 UV 的可写本地网格接缝，涉及隐藏网格和共享网格。三维视窗显示接缝的开关不控制保存行为。测试、交付前请使用工程副本。
- 保留[长测及设备风险清单](compatibility/2026-12-18-deferred-package.md)。单个入口写完、完成生成或单次编译均不表示整包可用于生产。

## 2026-12-18 · Selection 边界

- [Windows 试用版验收](compatibility/2026-12-18-selection-acceptance.md)记录覆盖升级、退出检查、撤销与插件。解包版的 9 组图形测试与 4 项原生测试通过，未验收所有外部插件或客户工程。
- 编辑网格复制已覆盖相同坐标的重叠副本。Ctrl+D 默认保留组件复制。要保留原组件的选择并复制整个物体，使用“编辑网格 → 复制整个物体”。复杂拓扑无法确认成员时先撤销检查。
- 本包的 Ctrl+1 切换独立显示，完整对象组需要显式建立书签。Maya 带面书签的工程请保留原件。这里的面书签读写、恢复视窗与拾取仍在独立环境中验证，未随 Selection 发布。
- 旧版边界保留在下方，按各自版本阅读。未签名、未启用 OptiX、原生文件需另装并授权相应软件等限制继续适用。

## 2026-12-18 · Assembly 边界

- [原生场景与 Windows 验收](compatibility/2026-12-18-assembly-acceptance.md)。已有实例只在共享关系和面角、材质均可证明时共用网格。回写共享顶点或 UV 前选中整组。Max 的 XRef Scene 仅供起始帧预览，未验证的嵌套引用和复杂插件仍有风险。
- 对象复制已与组件复制分开验收。此包中，编辑模式下复制网格元素可能使同网格上的组件集暂时无法回选。请保留旧工程副本，遇到提示先撤销并核实成员。多切割可处理已验证的三价和四价连接，未覆盖任意分叉。
- [Windows 试用包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-assembly-preview)为未签名的 Blender 5.4 Alpha 构建，未启用 OptiX。升级验收使用一次性目录。保留用户安装与历史人工结果。

## 2026-12-18 · Workshop 边界

- [原生与打包验收](compatibility/2026-12-18-workshop-acceptance.md)。Max 命名选择集按物体处理。只有重新导入的工程具备新清单，旧来源不会凭名称覆盖成员。Maya 与 Max 导入的共享对象仍会展开。回写保护共享几何。外部引用、复杂材料与插件节点需在可信工程副本中核对。
- 连续折切、跨缝及直切混用已有窗口样例。交叉、分叉和复杂重建仍可能无法判断组件归属。出现提示时请先核对所选区域再更新。
- [Windows 试用包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-workshop-preview)为未签名的 Blender 5.4 Alpha 构建，未启用 OptiX。物理多屏、数位板与客户插件组合保留人工检查。串行图形验收通过，不改变既有驱动异常的归因。

## 2026-12-18 · Isolation 边界

- [独立显示验收](compatibility/2026-12-18-isolation-acceptance.md)区分当前视窗开关、保存的书签和自动加载规则。当前书签保存物体，关联副本可能共享标记。通过脚本直接建立、链接或移动的对象仍按 Blender 机制处理。关闭跟随不会丢失最后一组显示。
- Maya 2026.2 的两个真实窗口样例都在退出时遇到启动脚本校验提示，未批准或修改安全设置。重开样例及回写副本的验证已完成。第三方插件还可能在加载时添加默认节点。请用可信工程副本。复杂参考层级、插件节点和专用工作区需单独检查。
- 多切割已覆盖两次直切、单面拐弯。此下载版本中连续折线、跨接缝折线、交叉及布尔运算仍可能需要手动更新快速选择集。对原始网格证据不足的情况保留选择。
- [Windows 试用版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-isolation-preview)尚未签名，基于 Blender 5.4 Alpha。本构建未启用 OptiX。多屏、数位板和实际客户工程未完成验收。早前显卡驱动故障的原因仍未确定，本机各图形任务串行执行。

## 2026-12-17 · Relations 边界

- [功能与复测](compatibility/2026-12-17-relations-acceptance.md)。组件集依据网格和成员证据继承。点合并后无法证明的整组会被拒绝，保留现有选择。旧方向记录不自动升级。独立显示仍按物体处理，关联副本可能继承书签。
- Maya 2026.2 原生直传覆盖指定对象及组件快速选择集。含未知域、实例、嵌套、整物体与组件混在一组时保留源组。对象与组重名时 Maya 内置菜单可能显示别名。使用单独副本比对。没有增加对 .max 的选择集映射。
- 本轮使用自建资产与隔离设置。Windows 构建基于 Blender 5.4 Alpha，未签名，未取得 OptiX SDK。第三方授权插件、实际项目和多屏设备仍需验证。

## 2026-12-17 · Groups 边界

- [快速选择集](compatibility/2026-12-17-groups-acceptance.md)保存于 .blend。对象副本可能保留原成员标记，共享网格数据会共享隐藏属性。有歧义时单独编辑副本，确认再更新。属性和连通完全相同的几何替换没有可靠的操作历史可查。
- 四孔板对照 324 次，其中近处合并的 11 项失去几何参照，程序保留现有选区。多面挤出、任意倒角或布尔、密集重建和跨软件回传仍需核对。组件目录只在用户主动维护时更新。
- 新侧栏按对象和网格组件列出。成员是手动快照，大量编辑后可点刷新。原生姿态入口保留。真实插件工程、多屏和数位板仍需人工验收。旧版本记录按各自的程序版本阅读。

## 2026-12-17 · Panels 边界

- [快速选择集](development/2026-12-17-quick-sets.md)支持本地对象与原生姿态选择集。网格组件不自动转换。含相同成员标记的副本会阻止有歧义的选择，选定正确对象再更新。脚本刚复制未激活场景又替换对象时需人工核对。
- [时间书签](development/2026-12-17-time-bookmarks.md)用带帧数前缀的普通时间标记，名称含前缀最多 63 个 UTF-8 字节。原生标记命令也会识别其起点。跨场景复制含自定义属性的其他标记仍有 Blender 原生风险。本版书签不使用该属性。
- [曲线筛选](development/2026-12-17-graph-flow.md)使用原生文本匹配，创建同名属性后需复核筛选。大纲定位使用 Blender 活动项。多显示器、数位板和客户插件未全覆盖。见[证据与复跑步骤](compatibility/2026-12-17-panels-acceptance.md)。

## 2026-12-17 · Workflow 边界

- “视图”书签保存相机指针和取景参数。相机变换和镜头跟随实际动画。不同相机切换会启用面板局部相机。禁止保存间接链接相机。书签引用可增加对象用户数，删除书签会释放该引用。
- 时间轴的打开基线取自加载回调时的场景预览。微调模式下的四元数分量设帧遵循整组保护。嵌套条带和多重微调引用还需实际项目验证。
- 通道盒新增菜单处理物体变换。不同旋转表示、只读或受保护通道跳过。可能扩展为整组设帧的 NLA 四元数要求全选四个可写分量。自动设帧未成功时应核对曲线。骨骼、约束和自定义属性仍使用各自的 Blender 编辑入口。
- 各视窗独立显示的书签保存在可编辑场景及本地对象上。复制对象时沿用成员标记。命名书签与预设列表在视窗“显示”菜单管理，热盒提供固定操作。预设只收纳对象类型过滤。六种新抬头读数重新打开工程时默认关闭。
- 时间高亮仅属于当前会话，预览范围沿用场景数据。使用时间轴刻度尺手势，其他区域保留原有选择和拖帧。Maya 专有节点、角色信息和插件状态没有可用数据来源时保留禁用。详见[本版验收](compatibility/2026-12-17-workflow-acceptance.md)。

## 2026-12-17 · Direct 边界

- [场景交换](development/2026-12-17-direct-scenes.md)需要同机授权。回写需要保留原始文件和绑定对象，拓扑改动请新建。未编辑且原件无变化的映射字段能保留原生数据。编辑后的整份工程不保证完全无损。复杂着色、程序化变形、子帧动作、骨骼、外部引用和第三方插件需按工程复核。
- 操作同步等待。单次独立宿主启动与转换设 180 秒超时。Tide07 单帧测试不能代表完整动画工程或其他机器性能。
- [抬头显示](development/2026-12-17-hud.md)中，当前帧、播放帧率、视图轴、导航器属于全局偏好。视图内编辑器须先有支持调整的操作。未映射的 Maya 项保持禁用。

## 2026-12-17 · 3ds Max 试用边界

[BAR-12 与 PR-09](development/2026-12-17-max-exchange.md)覆盖文件入口和独立样件。Windows 使用单独授权的 3ds Max 2026.3 进程，界面同步等待。批处理程序在测试机未取得许可。需另测其他版本、插件依赖、复杂绑定和引用路径。

## 2026-12-17 · Studio 试用边界

[验证记录与复跑](compatibility/2026-12-17-studio-acceptance.md)列出可复现的工程、窗口、插件及安装验证。Tide07 的一小时数据和本批构建分别记录。中断原因仍未确定，涉及真实图形窗口的测试在同一台机器上串行执行。

- PR-07、PR-08、PR-10 仍需实体数位板、混合缩放多屏、第二台 Windows 机器和团队实际插件组合。自动化通过不改访客状态。
- 多切割的逐点吸附和悬停覆盖了本批用例。左键连续拖绘、穿透与特殊约束沿用工具原有语义。高密网格的首帧耗时仍需独立测量。
- 发行件未签名。升级前关闭正在使用的程序。旧版手工解压目录需在安装窗口选择该版本的实际文件夹，不会自动删除其他副本。

## 2026-12-16 · Endurance 预览

[验收记录与校验值](compatibility/2026-12-16-endurance-acceptance.md) · [开发者复跑命令](../CONTRIBUTING.md#endurance)

- [主机中断与套索复验](compatibility/2026-12-16-endurance-risk.md)记录了一次 Windows 系统超时和一次驱动变更时段的套索失败。两次独立长测、默认与 OpenGL 套索复验通过，原始故障原因仍未确定。图形回放请逐项运行。
- [连续按键](development/2026-12-16-queued-tools.md)按键盘事件的实际顺序切换。正拖动操纵器、修改数值或使用第三方工具时，原有输入规则仍生效。热盒未执行命令就失焦时会收起，已调用的命令和文件浏览器仍按原规则处理松键。
- [多浮窗恢复](development/2026-12-16-workspace-identity.md)只在同一工程中接回存活的屏幕和编辑器。跨工程的个人布局不传递其他工程的图像与文本。请分别核对实体拔屏、混合缩放和插件编辑器。
- [长时间回放](development/2026-12-16-tool-endurance.md)使用合成场景。资源趋势需结合预热、撤销历史和显卡缓存判断。程序基于 Blender 5.4 Alpha，请先使用完整工程及其关联库的副本验证实际制作流程。

## 2026-12-16 · Interaction 预览

[验收记录与校验值](compatibility/2026-12-16-interaction-acceptance.md) · [开发者复跑命令](../CONTRIBUTING.md#interaction)

- [打开工程后的原生报告](development/2026-12-16-open-reports.md)在同一窗口自动切入 AxisMeld 工作区后显示。新旧主文件与链接库混用时，旧代理升级可能导致链接缺失。提示不会修复缺失项或替你保存。请保留原文件，用副本核对主文件和依赖库。
- [底栏帮助](development/2026-12-16-status-help.md)随指针和工具切换。模态操作、工作区指定文字、报告与进度优先。窄窗口可能缩短提示。Maya 实机未能稳定触发所有悬停文案，仍需人工核对中英文与不同显示缩放。
- [套索选择](development/2026-12-16-tool-qa.md)调整 3D 视窗默认修饰键。遮挡、投影和撤销仍由 Blender 处理。手柄、原生预设和个人改键保持原行为。Maya 对照已写出两份一致结果，两次退出均超时，不能据此确认正常退出。
- [工具架保存](development/2026-12-16-shelf-qa.md)遇到内容变化时拒绝覆盖，请重新加载再编辑。遇到占用或只读时先检查权限或稍后重试。未使用同一文件锁的外部写入程序仍可能造成冲突。
- [恢复上次布局](development/2026-12-16-workspace-stability.md)只复用相同的已恢复布局。不同布局和主动复制的工作区可能有编号后缀。合成工程回放未覆盖实际断电、物理拔屏或客户工程恢复。请先在副本上核对旧启动文件、插件和链接库。

当前仍为 Blender 5.4 Alpha 上的生产试用版。隔离测试和实体设备验收分别记录，人工状态沿用原表。

## 2026-12-16 · 同组页签、崩溃报告与工具拖选

[Crash](compatibility/2026-12-16-crash-acceptance.md)在同组拖回时有预览，释放后却保留了原页签。Redock 已修复。请先点同组的 **3D 视图**，再把相邻的分类页签拖到右侧栏，看到预览后松开。按 Esc 可取消。整组拖手仍操作整组。

[Redock 验收与复现方法](compatibility/2026-12-16-redock-acceptance.md) · [崩溃报告](development/2026-12-16-crash.md) · [工具拖选](development/2026-12-16-tool-select.md) · [侧栏回收](development/2026-12-16-redock.md) · [工作区菜单](development/2026-12-16-workspace-popup.md) · [安装器](development/2026-12-16-installer.md)

- Windows 交互进程的观察器启动后才能记录已识别的故障。启动前故障、断电、普通结束任务、后台批处理或无法识别的退出不保证有报告。操作列表仅供复现参考。原生恢复功能保留。
- 报告默认留在本机。开通自动提交后，允许联网时会使用单独授权的 GitHub 账号公开创建 Issue。撤销本机授权不能删除已公开的内容。专项自动化使用模拟接收端，不验证真实账号和公共接口。
- 工具拖选仍尊重自定义键位、备用工具及原生手柄。侧栏回收针对独立分类，整组拖动和普通编辑器保留原停靠行为。仍需在实体鼠标、不同缩放与多显示器上人工验收。
- 安装器未签名，和 ZIP 使用相同的程序与资源。请核对各自校验值，使用独立目录，工作工程及个人设置先备份。

## 2026-12-16 · Cycles 界面同步渲染修复

官方 Windows Blender 5.3.0 的六组测试均通过。同一脚本在上游 5.4 Alpha 的同基线构建中复现了 Layers 的四次同步退出。修复版保留断言，六组全部通过。

[Render 版验收与复现方法](compatibility/2026-12-16-render-acceptance.md) · [渲染上下文](development/2026-12-16-render-context.md)

- **Render 版**　使用原生函数释放临时渲染上下文，并恢复配对的窗口和 GPU 上下文。界面中的 Cycles 同步脚本保持原调用方式，无需改为异步。
- **验证范围**　Vulkan 和 OpenGL 指窗口绘图后端，Cycles 样件使用 CPU。其他 GPU、驱动、插件及实际生产工程仍需复测。请保留工程副本并记录使用的后端和设备。

## 2026-12-16 · 层编辑器与集合归属

**旧版 Focus 和 Layers 的 Cycles 提醒**　本机 Windows 的 Focus 和 Layers 在有界面时同步调用 `bpy.ops.render.render()` 会触发底层断言并退出。请先保存工作。常规渲染可用顶部渲染按钮或 Ctrl＋Enter。脚本可改用后台进程，或在界面调用 `bpy.ops.render.render('INVOKE_DEFAULT')` 并等待作业完成再读取结果。两种方式均已用样件验证。

本机 18 项对照有 6 次同步退出，Vulkan 和 OpenGL 均出现。原生 Blender 键位及 Maya 键位均能复现。在调用任何集合修改前已触发。断言出现在渲染清理的 GPU 上下文恢复阶段，详见[Layers 验证](compatibility/2026-12-16-layers-acceptance.md)。

[层编辑器版本验收](compatibility/2026-12-16-layers-acceptance.md) · [层成员选择](development/2026-12-16-layer-members.md) · [集合归属编辑](development/2026-12-16-layer-edit.md)

- **操作范围**　对象模式下可用。状态图标选择可见且可选的成员，包括子集合。没有可选成员时保留选择。名称独显、Shift 扩展、眼睛和局部集合沿用原操作。
- **多集合与渲染**　眼睛左侧的菜单直接修改集合归属。添加可保留多条路径，移除仅断开直接链接。共享集合的场景可能一起变化，请用副本核对大纲、视图层排除和最终渲染。
- **场景保护**　若移除会让对象失去某个场景的最后一条路径，先链接到该场景根集合。只读目标、库覆盖、导入器管理的集合及可能造成实例循环的操作受到限制。保留原生大纲和兼容界面。

## 2026-12-16 · 侧栏焦点与底部命令搜索

[侧栏与底部搜索版本验收](compatibility/2026-12-16-focus-acceptance.md) · [侧栏操作范围](development/2026-12-16-sidebar-focus.md) · [底部搜索](development/2026-12-16-status-search.md)

- **适用区域**　仅 AxisMeld Maya 布局和键位下的 3D 视图通道盒、属性编辑器与建模工具包。结束输入后可直接轻按 Q、W、E、R，使用 Ctrl+A 切页、Ctrl+Y 重做。曲线和晶格编辑时 Ctrl+A 仍在主视图全选，侧栏不额外触发。按住工具键配合鼠标的标记菜单仍在视图内使用。
- **底部搜索**　使用当前窗口明确的 3D 视图来源，未指定时优先最大可见 3D 视图。无 3D 视图时仅返回原生状态栏可用命令。Python 控制台和信息按钮各自打开独立窗口。
- **输入焦点**　编辑名称或数字时，Ctrl+A 选中框内文字，Ctrl+Y 与 Ctrl+Shift+Z 重做框内输入。数值拖动、弹窗和其他正在进行的操作保留原交互。确认或取消后再切换。
- **键位优先级**　工具、切页和场景重做取当前视图已启用的绑定。用户改键或停用后按实际分配处理。原生侧栏、插件页、其他编辑器和兼容界面保留原行为。实体输入设备和插件组合仍需复测。

## 2026-12-16 · 通道盒、工具箱与时间轴

[通道盒版本验收](compatibility/2026-12-16-channels-acceptance.md) · [改动前对照](compatibility/2026-12-16-channel-input.md) · [输入范围](development/2026-12-16-channel-input.md)

- **作用位置**　只在对象模式的通道盒中改变平移、旋转、缩放的数值录入。Blender 原生属性、常规侧栏、骨骼、层和锁按钮仍按原有规则工作。
- **写入范围**　直接输入给可写项赋相同绝对值，重输活动项原值也会同步。Alt＋单击后松开 Alt 再输入只改活动项。仅在确认时按 Alt 则应用活动项的改变量。普通拖动和 Alt 拖动保持原来的行为。
- **数据保护**　逐项跳过锁定、只读或被驱动的通道。旋转表示不兼容时不跨表示复制。活动轴锁定时，其他可写的选中项仍可更新。与 Maya 实测有一处取舍，单纯查看后离开数值框不会同步原值。真实插件、绑定控制器和实体输入设备仍需复核。
- **[最近工具](development/2026-12-16-toolbox.md)**　只保留会话内可用的非固定内建工具，按窗口、工作区和模式区分。重新打开文件后清空。双击仅对六个基础工具和最近工具格生效。
- **[时间轴](development/2026-12-16-frame-step.md)**　仅 AxisMeld 的前一帧、后一帧固定为一帧。可配置跳转仍在播放选项，Blender 原生时间轴、序列编辑器和键位保留。

## 2026-12-16 · 个人工作区、专业预设与属性页签

[工作区验收与复现方法](compatibility/2026-12-16-workspaces-acceptance.md) · [工作区规则](development/2026-12-16-workspaces.md) · [属性页签](development/2026-12-16-property-tabs.md)

- **保存范围**　正常退出和换工程前保存第一个普通主窗口及其从属浮窗的最近稳定布局。其他主窗如需保留，请分别另存。菜单集和工具架仍由各主窗共用。命名记录要用“更新已保存的工作区”写回。
- **工程优先级**　启用“加载用户界面”且工程带有 AxisMeld 工作区时采用工程布局。可手动“恢复上次布局”。个人配置保留视图方向和投影模式，不带走场景坐标、选中对象、隔离成员和图像。相机视图跨工程恢复为普通视图。
- **恢复受限**　最多 64 份个人布局，单份 512 KiB，配置共 8 MiB。每份最多 16 扇从属浮窗，每屏 128 个分区、512 个编辑器与历史页。配置损坏或版本未知时保留原文，参见[备份恢复](development/2026-12-16-workspace-storage.md)。缺插件或浮窗分区放不下时先修复环境，再尝试恢复。实体撤屏与混合缩放仍需实测。
- **属性范围**　紧凑侧栏按选择提供常用属性。材质颜色和粗糙度控制视口显示，节点仍在着色器编辑器。“在新窗口打开属性编辑器”可访问完整原生属性，窄栏显示“完整属性”。

## 2026-12-16 · 视口显示、停靠与工具架

- [视口预览与复现方法](compatibility/2026-12-16-continuity-acceptance.md)覆盖 RET-06～08。只有内置“全部”和“无”两种视口类型组合。手动改变类型后会按实际值显示选择状态。视口类型过滤尚未实现个人命名预设、修改星号、自动加载选择或组件级隔离。
- “移除选定对象”保留选择和空隔离。原生“从局部视图中移除”保留 Blender 的取消选择与退出行为。恢复任意对象类型的显示与可选性时用“显示 → 视口 → 对象类型”。
- 已模拟窗口缩放和不同界面比例。共享边界无法独立移动的完整网格仍可能联动。物理撤屏、不同显示器之间的缩放切换待实测。

## 2026-12-16 · 默认界面与历史

- 公开包只运行 `AxisMeld.exe`。从左上角菜单 → 偏好设置 → 界面 → 显示切入 Blender 兼容界面。用编辑 → 偏好设置 → 界面 → 显示切回 AxisMeld (Maya)。关闭自动保存偏好时需手动保存。用户自己的场景内容不会因为界面选择被移除。
- 旧版把多个页签历史混在一起的工程没有原始归属记录，无法事后精确恢复。请用副本复核。物理撤屏、混合缩放和插件操作仍待人工核对。
- 命令行后台处理和显式 `--factory-startup` 供上游兼容性及自动化基线使用。支持的交互路径为普通图形启动，主窗口至少需要 480 × 300 个界面单位。

## 2026-12-15 · Controls 当前边界

[验收证据和版本](compatibility/2026-12-15-controls-acceptance.md) · [后续任务](ROADMAP.md) · [接手步骤](../CONTRIBUTING.md)

| 领域 | 已有行为 | 仍需验证或开发 |
| --- | --- | --- |
| 功能保留 | 已核对发布前后命令、动作、工具和编辑器的稳定标识。两种视图栏均验证过标准扩展回调 | 第三方自绘 UI 和已有个人配置仍需实测。旧入口消失、状态被覆盖或撤销异常优先反馈 |
| 独立显示 | Ctrl+1 以当前视图隔离对象。原扩展到顶点选择可用 Ctrl 点击顶点图标 | 编辑模式暂时无法只隔离选中的面。动态书签、自动加载仍未接入 |
| 窗口与输入 | 已可拖动页签或整组、分割、浮起和回并。工具切换、取消和连续撤销已有窗口回放 | [实体多屏、混合缩放](development/2026-12-15-docking-monitors.md)、手写笔与插件自管操作分别核验 |
| 交换文件 | [静态 FBX 样例](compatibility/2026-12-15-maya-exchange.md)已通过修复后复测。可信 .ma 和 .mb 可经本机授权 Maya 转换 | [复杂数据可能丢失](development/2026-12-15-scene-bridge.md)。[3ds Max](development/2026-12-17-max-exchange.md) 经 FBX 中转，请保留原件 |
| 生产试用 | 发布 ZIP 已匿名取回、重验并启动 | 仍需另一台 Windows 完整构建、真实插件和工程副本验证。自动测试不改变[人工记录](compatibility/2026-10-12-tests-by-entry.md) |

## 早期记录

以下内容按原版本保留，涉及版本、灰项和已修复现象时以对应提交为准。

## 2026-12-15 · 工具栏、热盒和菜单切换

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-unified-tools-preview) · [验收记录](compatibility/2026-12-15-unified-tools-acceptance.md) · [源码与校验值](compatibility/2026-12-15-unified-tools-preview-snapshot.json)

旧版点击工具栏未接管、打开菜单时预览被取消、快捷键插件漏报和改绑后误报已经过实测修正。单个切割起点不新增几何，菜单内容与撤销后的选择可能和 Maya 不同。操作期间先结束旧编辑再运行非工具的即时命令。优先用项目副本检查实体输入、第三方扩展、不同 DPI 与文件交换。旧版 FBX 回读诊断保留。

## 2026-12-15 · 操纵器拖动与工具键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-drag-keys-preview) · [验收记录](compatibility/2026-12-15-drag-keys-acceptance.md) · [源码与校验值](compatibility/2026-12-15-drag-keys-preview-snapshot.json)

[操纵器拖动、菜单启动与单点确认](development/2026-12-15-drag-keys.md)已复测。较早记录中的拖动提前切换与多留一次撤销已修正。Maya 边上单点能拆边，AxisMeld 仍使用原生切割。空闲 Enter 仍是重命名。系统自动连发、平板驱动、第三方模态和真实交付工程待人工复核。默认 FBX 回读诊断沿用原有提示。

## 2026-12-15 · 确认编辑与切换工具

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-handoff-preview) · [验收记录](compatibility/2026-12-15-tool-handoff-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-handoff-preview-snapshot.json)

[与 Maya 的细节差异](compatibility/2026-12-15-maya-tool-comparison.md)集中在手柄拖动中点按、单点拆边及空闲时手动 Enter 重命名。暂时保留新工具优先、原生切割和空闲键位。鼠标点击工具栏、第三方模态操作和实物输入设备仍需单独核对。以前版本默认 FBX 导入的索引诊断仍需注意，本批未改文件交换。

## 2026-12-15 · 工具切换与 Maya 中文术语

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-switch-preview) · [验收记录](compatibility/2026-12-15-tool-switch-acceptance.md) · [源码与校验值](compatibility/2026-12-15-tool-switch-preview-snapshot.json)

本批已验证对象和网格编辑的常用键盘工具切换及连续撤销、重做。真实设备、第三方冲突、鼠标点工具栏和未覆盖的操作仍需单独核对。术语适配限 Maya 界面，Blender 原生区域保留原译名。使用[试用指南](development/2026-12-15-windows-pilot.md)在副本中复核 TK-01～12。沿用上版默认 FBX 导入的静态样件索引诊断，本批未改文件交换。

## 2026-12-15 · 视窗最大化与专注模式

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-panel-display-preview) · [验收记录](compatibility/2026-12-15-panel-display-acceptance.md) · [源码与校验值](compatibility/2026-12-15-panel-display-preview-snapshot.json)

同帧轻按空格的误播放与专注重开工具标题栏已修复。文字编辑时 Shift＋空格插入空格，先退出文字编辑再还原。第三方扩展在部分雕刻、绘制模式可能抢先处理按键且无诊断。PD-01～09 待人工。

静态样件默认 FBX 回读产生面角边索引报错，导入后数据一致。文件 → 导入 → FBX (.fbx) (Legacy) 对同一份文件连续三次无报错。此项未修改原生导入算法。真实接收软件、复杂资产和动画交换仍需验证。

## 2026-12-15 · Ctrl＋A 与属性、通道入口

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-attribute-channel-preview) · [验收记录](compatibility/2026-12-15-attribute-channel-acceptance.md) · [源码与校验值](compatibility/2026-12-15-attribute-channel-preview-snapshot.json)

四模式 Ctrl＋A 的旧冲突已解决。没有可用 Properties 的视窗只打开原生 Item（条目）侧栏，用户固定的目标不变。通道端使用原生变换，尚未适配 Maya 层管理或节点历史。Space 热盒中的同名项保持灰显。AC-01～08 待人工。

本版 Shift＋空格沿用资产架开关。Maya 2026.2 用于放大当前面板，Ctrl＋空格用于隐藏周边面板。原生资产架可从视图菜单进入。以下交付按版本查阅。

## 2026-12-15 · F2～F6 与标题栏滚动

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-menu-sets-preview) · [验收记录](compatibility/2026-12-15-menu-sets-acceptance.md) · [源码与校验值](compatibility/2026-12-15-menu-sets-preview-snapshot.json)

在编辑网格的窄视窗，F5 的九个平铺菜单可能使右端着色控件暂时位于可见范围之外。按用户决定保留平铺。在标题栏空隙用 Alt＋中键左拖可显示右端，右拖返回。实测单独中键无效，Ctrl＋滚轮可能改变经过的变换方向控件。保留原生行为。

本版 Ctrl＋A 仍在对象、网格、骨架和姿态模式全选，Maya 2026.2 则切换属性编辑器和通道盒。对象和网格另有 Ctrl＋Shift＋A 全选。未把 Blender 侧栏与属性编辑器当作 Maya 的完整功能等价物。MS-01～07 和此前未验收的交互仍待人工。

## 2026-12-15 · 右侧工具面板与空白右键

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-empty-rmb-preview) · [验收记录](compatibility/2026-12-15-empty-rmb-acceptance.md) · [源码与校验值](compatibility/2026-12-15-empty-rmb-preview-snapshot.json)

空白右键的完成工具仍灰显，保留子级与保留 UV 未接入。停留参数为试用值。RD、Q、ER、TR、TS 条目都等待物理鼠标和显示缩放确认。P-08 和 C-07 的原始空白行为已转入历史。下方为历史记录。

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

更新：2026-10-13，首批 GUI 收敛的历史起点为 `b9d0977557c6e2991810bc91f3f9d6b117a16eb8`，本批版本见下文。本文件区分已确认未关闭的问题、尚未开发的能力和待人工验收，不把灰色占位、自动测试通过或历史用户反馈互相替代。

**当前交付（2026-10-13）：双语界面完整预览已发布并核验。** 目标标签 `axismeld-2026.10.12-bilingual-ui-preview`，仅 `en_US`/`zh_HANS`，默认英文。构建、翻译运行时、真实偏好迁移、GUI 与英文几何均有本批证据；具体范围见[双语验收](compatibility/2026-10-13-bilingual-ui-acceptance.md)。公开 ZIP/匿名下载/独立启动和 Pages 六资源核验通过，身份见[发布快照](compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)。

**上一已核验交付（2026-10-11 18px companion preview）：热盒下方列表 18 像素预览已发布。** 仅将热盒下方伴随列表及其级联普通行高设为 18 逻辑像素（100% 界面缩放），Options 宽 18、细分隔 4.5；文字、图标、列宽和留白沿 18/24 的局部比例同步，高 DPI 保持 Blender 界面缩放规则；周围方向按钮、四视图间隔、主热盒栏及普通原生菜单保持原尺寸。完整条目、底部避让和说明无空间时隐藏的规则保持，不折叠、不滚动，不随窗口继续缩小。 沿用 Blender 5.4 Alpha 固定上游 `754ebe3c4b4e1402a159df6e1e58823cc93ef887`，本批未再次合并上游。6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过。[下载新版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-18px-companion-preview)，源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`；匿名下载、干净解压及工厂启动已核验。详见[本批验收](compatibility/2026-10-11-18px-companion-acceptance.md)与[发布快照](compatibility/2026-10-11-18px-companion-preview-snapshot.json)。本批 Pages `b448822d223e` 的 6 个公开资源逐字节核验通过。公开目录 345 项（当前 331、历史 14），47 项仅历史已测，当前初始未测 284、全表初始未测 298；最新标记 GU-28。既有编号与人工结果保持，自动化不替用户勾选。新增建模、Skin/Skeleton、UV 算法继续暂停。

当前优先级（2026-09-29 用户更正）：**先完成 UI、交互和快捷键对齐，暂停新增功能**。P1 为当前 UI/输入阶段应优先处理的对齐和验收；P2 为支撑交付或后续验证；P3 为已明确后置的新增功能。下述后置建议不是当前实施授权；进入实现前先核实源码和对应设计。

状态依据：[修改日志](CHANGELOG.md)、[统一人工清单](compatibility/2026-09-14-manual-test-ledger.md)、[Rigging 设计及交付记录](development/2026-09-17-rigging-workspace.md)、[公开目录](../tools/testing_site/catalog.json)。A1 已实现一次 Normalize Weights / Prune Small Weights 与独立 Options；[审计与验证](development/2026-09-17-skin-weight-cleanup.md)记录其有界行为。U0–U3 当前范围的实现已完成；Influences 等新算法继续暂缓，整批验证与发布状态见本页开头。

## 中英文界面本批验证与公开交付（P1）

- **原生身份与翻译**：最终 build-attempt-03、干净安装 6,529 个文件与 153 项选定资源通过；原生 2 组 114、Python 7 组 90、3,737 个固定源词运行时与 129 项原生按钮/英文往返通过。两项语言、仅简中 MO、完整字体栈及正确翻译上下文已核对。
- **偏好与数据**：baseline-05 的 5 种旧偏好、verify-04 的 7 次新进程通过；中文保存重启、重载工厂启动布局保留已保存 prefs、工作区实际名称及 Modeling 识别通过。该重载不重置全部偏好，后台检查不冒称 GUI 切换；真实 Modeling/Rigging 切换在最终 GUI 中另验。
- **显示与交互**：既有 hotbox-repost/context-entries/tools 三套回归和最终双语 GUI 的 52 条记录通过。中文说明在 840×480、150% 下全长 3 行可读，200% 无空白时不新增说明像素，真实全屏恢复后重新显示；英文 100%/150% 的伴随列表为 18/27px，方向按钮相对既有基线不变。 Options 默认值、灰项能力、18px 逻辑行高、Views 间隔和说明不遮挡菜单的行为保持。 实际截图中按钮内边的 88 项净间隔与同语言/缩放的 Views 标杆比较通过，未读取原生布局坐标代替实际按钮。
- **公开交付已核验**：完整[双语预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.12-bilingual-ui-preview)已公开发布；功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，运行 EXE 与本批验证相同。6,532 个发行文件、153 项选定资源、独立解压/工厂启动、匿名下载和公开包 3,737 源词运行时已核验。Pages `af31ae30e55c79781b3ff42e8d811d2f71ca7725` 的六个公开资源逐字节一致。 见[发布快照](compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)；49 项 BI 仍待人工，不能以发布或自动化代替测试。
- **人工与目录**：公开目录为 394 项（当前 380、历史 14），保留 47 项历史已测标记；当前初始未测 333、全表初始未测 347。本批新增 49 项 BI 验收，新增标记共 50 项（含保留 GU-28）。既有编号与人工结果保持，自动化不替用户勾选。 本地网站 14 项浏览器检查通过，术语/手感/任意插件或生产 Rigify 仍需人工。

## 当前 GUI 收敛与验收（P1）

上一 18px 批次完成热盒下方列表及级联 18 逻辑像素行高调整与独立新构建交付，验收见[18 像素列表](compatibility/2026-10-11-18px-companion-acceptance.md)。周围方向按钮、Views 与普通菜单保持原尺寸；先前固定主干、Modeling 灰项保护、W/E/R 重复唤出复位、菜单快捷键/Options 和极低窗口说明避让保持。

- **目录与输入**：58 默认命令、60 条含别名绑定、7 个操纵器辅助入口、3 个原生模态持键入口、499 条原生继承、45 条移除、187 个受保护 keymap；基准/生成 keymap 为 281/282。原 18+2 参考已核对；静态定义一致不能直接推导行为等价。
- **已实施修复**：转换/当前工具/空组件预选、A History、X/V/J 临时吸附、9 空动态目录与 Grease Pencil 键位保护。定向审查同时修复原生模态取消残留、Face Path 接线/门禁、preheld Ctrl 时序、History 队列目标变化及 File 窗口残留松键泄漏。
- **File 交付边界**：只开放 Open Scene / Save Scene As 两条正文，无新增默认快捷键；精确 token 穿过未保存场景/修改图像确认链，只把捕获松键交给对应窗口。独立 Options 和其他未实现 File/Window 项保持原状态，不跳过原生确认。见 [File 设计](development/2026-10-11-file-window-release-design.md)。
- **上一 18px 批次验证状态**：6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过；实际范围见[本批验收](compatibility/2026-10-11-18px-companion-acceptance.md)。公开目录 345 项（当前 331、历史 14），47 项仅历史已测，当前初始未测 284、全表初始未测 298；最新标记 GU-28。既有编号与人工结果保持，自动化不替用户勾选。
- **能力边界**：D 自定义/独立枢轴、C 曲线吸附、F12 UV 域、1/2/3 平滑预览、Shift+J 相对模式后置；独立 Vertex Face、动态数据提供器仍缺能力。未接管 Blender 原生扩展键不宣称 Maya 等价，不因此扩大当前算法范围。

范围见 [UI/输入阶段](development/2026-09-29-ui-interaction-shortcuts.md)。高 DPI、任意插件/资产规模和实体鼠标手感保持单独验收；后续发现的具体 UI 缺陷继续优先修复。

## 已确认仍存在的问题和限制

### AXM-ISS-001 · 历史完整 native 包发布门禁已关闭；跨机自动化仍后置（P2）

- **当前双语批次**：本地构建/迁移/GUI/几何及完整包/公开下载/Pages 均已核验，当前发布门禁关闭；跨机统一自动化仍后置，不把本批发布当成所有机器均已验证。历史对应批次证据保留。
- **范围与证据**：当前发布包已有重新解压启动、源码资源比对及公开下载核验；这不证明一台全新机器仅凭仓库即可重复整条开发交付过程。历史候选组装与发布步骤使用过本机脚本、旧安装及回执，不能把这些旧目录当成新机器的必要输入。
- **已完成部分**：A1 已在独立 Windows checkout 完成公开基线审计/启动/GUI，增加固定 native 基线的 Python 包组装工具并发布 Skin 包。9 月 18 日已完成新环境原生构建、干净安装、141 个资源核对、所选五组 1,982 项 CTest、20 项 Runtime 和指定显示条件下的 GUI 验证；不能继续把“新机原生构建”列为未做。
- **历史 GUI 批次已完成部分**：新 native 构建及针对性测试已执行，仓库已有完整安装静态审计工具；其正式模式核对提交源码、全部文件、受管模块集合、许可、运行库和 ZIP，拒绝残留模块、未扫描文本及 ZIP 文件/目录冲突。此工具不证明二进制可复现构建，也不替代实际启动。
- **首批关闭证据（历史）**：完整原生 `axismeld-2026.10.11-gui-preview` 已发布，功能与 native 源码均为 `41d71f26ccf12be5addd5c3453106bfa66f8de5f`。297,073,941 字节 ZIP 与校验文件已匿名重新下载核验；完整解压 6,498 个文件、144 项资源通过静态审计，工厂/portable 启动和解压包 File、上下文、临时吸附回归通过。线上目录 330 项、13 项新增与新 buildId 一致，见[发布快照](compatibility/2026-10-11-gui-preview-snapshot.json)。
- **文件完整性边界**：干净 ZIP 不含生成缓存；运行后新增的 517 个 pyc 仅为缓存，manifest 记录的 6,497 个文件完全不变。历史对应批次门禁已经关闭，不再列作未交付；当前双语批次另验。
- **跨机边界**：历史新机原生构建已经完成；跨机统一自动化、不同机器运行与可复现二进制仍需独立验证。一次本机完整包发布不证明每台新机器的全链验证已完成，相关工程保持后置。
- **后续交付规则**：继续记录源码修订、工具链、完整文件/资源清单与包校验值，独立解压启动及公开下载必须一致。旧 native 的 Python 组装器不适用于含新 C++ 的版本，不得关闭保护或拿旧可执行文件冒充新构建。
- **入口**：先读[当前构建与交付](BUILD_AND_DELIVERY.md)和[换机接续](HANDOFF.md)，再按需参考[Windows 历史构建基线](build/windows.md)、[上游更新](build/upstream-update.md)、[默认布局生成器](../tools/utils/axismeld_rigging_workspace_asset.py)与[构建身份核验](../tools/axismeld/verify_windows_build.ps1)。旧文档的固定机器路径和分支不能直接覆盖当前接续指引。

### AXM-ISS-002 · Isolate Select 书签动态参考仍不完整（P2，来源采集问题）

- **范围与证据**：Maya 的 `Current Pane → Show → Isolate Select → Bookmarks` 动态构建回调曾在隔离环境报原生命令错误。固定 `Bookmark Current Objects` 及 Options 已确认，动态书签成员未完整验证。不要与已核对的 `View → Bookmarks` 相机分支混淆，也不要称为当前 Blender 崩溃。
- **下一步**：单独复核该 Maya 原生回调和非空书签场景，先标明 UI 参考与占位边界；新增 Blender 场景数据提供器暂缓。原始命令文本只作参考，不执行到 Blender。
- **完成标准**：有固定结构及非空动态成员的独立证据，运行时成员反映当前场景；没有提供器时保持明确不可用状态，不伪造完整菜单。
- **入口**：[动态菜单边界](development/2026-09-14-maya-dynamic-menu-boundaries.md)、[参考快照](reference/maya2026-menu-tree.json)、[层级验收边界](compatibility/2026-09-15-maya-hierarchy-acceptance.md)。

### AXM-COMPAT-001 · Object Mode 的 Global 缩放差异（P3，用户决定不开发）

- **现状**：旋转对象的 Global 单轴缩放保留 Blender 原生变换计算，不保证与严格世界轴几何缩放等价；此差异未修复。
- **处置**：用户试用后明确无需开发，暂无开发计划，不阻挡建模或 Rigging；只有用户重新提出才启动。不得自行烘焙网格、应用旋转或增加隐藏补偿父级。
- **重新启动标准**：先确认参考操作与预期，再界定基础几何、修改器、层级、共享数据和 Undo。历史讨论不是待实施承诺。
- **入口**：[完整兼容性记录](compatibility/global-object-scale.md)、[变换命令声明](../scripts/modules/axismeld/commands.py)。

截至上述发布记录，未从最新证据确认仍未修复的阻断性崩溃或数据破坏问题。这不是“已知零缺陷”的保证；旧安装的应用级 CTest 历史失败也未被当成当前发布包失败。换机后应针对实际安装重新验证，不能沿用旧安装结果。

## 后置功能积压（当前暂停新增）

### Skin 当前适配与后置 Influences（P3）

当前 Skin 已有真实 `Armature Deform`、`Weight Paint Mode`、`Weights`、`Vertex Groups` 和 `Vertex Group Specials` 子菜单。归一化、清理、平滑、镜像、传递、限制权重数量等 Blender 操作已经可以从原生子菜单使用。Maya 正文和 Options 保留为灰色占位的部分，不能因此写成“功能已实现”。

| 建议顺序与范围 | 已有能力与需要补齐的部分 | 完成标准 |
|---|---|---|
| 1. Normalize Weights、Prune Small Weights（A1 已实施） | 单活动网格/唯一骨架的变形骨组；锁定、非骨骼组和选区保持，严格阈值、零值与最强保留有明确规则；独立 Options。 | 自动结果与 GUI 验证见 A1 设计；RG-15～RG-20 待人工验收。多骨架、共享/链接网格和多对象 Edit 暂拒绝。 |
| 2. Edit Influences（暂缓） | 尚未新增适配；恢复功能开发后建议先 Remove Unused，再 Add、Remove。可复用 A1 上下文保护与原生 Undo/Options 结构，但删除未使用组必须检查全网格，含隐藏和未选顶点。 | 正确处理锁组、非变形组、其他用途引用、多骨架和只读数据，验证删除后索引及活动组；不把一般顶点组删除当成完整 Influence 操作。 |
| 3. Bind/Unbind Skin 流程 | 原生四种 Armature Deform 已接入。Maya 位置的绑定参数、解绑保留权重/变换及修改器范围尚未适配。 | 明确只处理哪个骨架、网格和修改器；结果可观察且可撤销，不误删其他权重或变形器，不冒充 Maya 专有绑定算法。 |
| 4. Mirror/Copy Skin Weights | 原生 Mirror 和 Transfer Weights 已有；单向复制、镜像轴、源目标、骨骼名和空间映射需单独适配。 | 不因活动对象顺序产生反向覆盖；验证方向、不同拓扑、锁定、未匹配骨骼及 Undo，并公开算法差异。 |

实现前必须保留这些语义边界：

- Blender **Normalize** 把活动顶点组的最大值缩放为 1；**Normalize All** 才是逐顶点权重和归一化。后者默认锁定活动组，并会选择变形骨组范围，不能只换标签后直接声明等价。
- Maya Normalize 菜单的 Disable、Enable、Post 是持续模式；一次归一化或绘制工具的 Auto Normalize 不能代替完整模式语义。
- Clean 删除阈值以下或等于阈值的权重，包含组范围和 `keep_single` 参数；Prune 的目的相近不代表默认参数、锁定与归一化行为完全一致。Smooth 现有操作针对选中顶点；仅凭名称和菜单说明不能确认与 Maya 平滑算法等价。
- Limit Total 是一次性裁减，不是持续约束最大 Influences。Hammer、Interactive Bind 等没有等价实现的项继续灰显。

依据：[Rigging 目录](../scripts/modules/axismeld/rigging_workspace_catalog.py)、[原生 Rigging 入口与上下文保护](../scripts/startup/bl_ui/space_axismeld_native_rigging.py)、[原生权重菜单](../scripts/startup/bl_ui/space_view3d.py)、[顶点组操作实现](../source/blender/editors/object/object_vgroup.cc)、[Maya 菜单参考](reference/maya2026-menubar-tree.json)。

### 建模与 UV 功能计划保留；交互问题转入当前阶段

| 范围 | 当前缺口 | 下一步与完成标准 |
|---|---|---|
| M2 组件和工具上下文 | 前三个 GUI 入口与取消恢复已在本批实现，回归状态见本页开头；独立 Vertex Face 选择域未完成。 | 已有入口按 GU-01～GU-05 验收；需新增选择域或算法的部分暂缓。保留原选区、取消、按键释放、QWER 重复唤出和原生 fallback，不以“已有组合菜单”关闭全 M2。 |
| M3 建模语义适配 | Separate、Remesh、Cleanup、Transfer Attributes、Duplicate Special、通用 Similar 等仍有明确不可绑定原因；NURBS、曲面连续性和特定 deformer 关系保留独立缺失计划。 | 恢复功能开发后按 `M3-P-*` 稳定计划 ID 收敛，用真实几何与参数语义验收；相似原生操作可独立保留，不以错误 Maya 名称执行。 |
| UV 全工作流 | 已保留原生 UV 菜单与部分投影操作，但完整 Maya 风格 UV 工作区和操作链未完成。 | 恢复功能开发后先定义选择、展开、编辑、打包及跨编辑器上下文范围，再做小批真实操作与 Undo 验证，不把入口齐全当作完整工作流。 |
| 完整 Paint/Hair 与其他领域 | 完整绘制/毛发已明确后置；其他菜单集的结构可达不代表全部动画、FX、渲染算法完成。 | 保留既有原生能力和占位，用户明确新范围后独立设计；不因 UI 优先而删除原有缺失计划。 |

入口：[统一清单的已知边界](compatibility/2026-09-14-manual-test-ledger.md)、[M3 能力与计划映射](maya-mapping/2026-09-14-m3-modeling-coverage.md)、[稳定缺失计划声明](../scripts/modules/axismeld/modeling_gaps.py)、[禁止错误语义绑定的清单](../scripts/modules/axismeld/maya_menu_catalog.py)、[总体架构](design/2026-09-08-axismeld-architecture.md)。

## 待人工验收

下表为已发布 `catalog.json` 的初始统计，并非所有访客的实时进度；本地网页 14 项检查及 Pages 六资源逐字节核验通过。全部旧编号和人工状态保持，49 项 BI 仍待人工：

| 口径 | 数量与含义 |
|---|---|
| 全部稳定编号 | 394 项 |
| 当前有效验收 | 380 项 |
| 已替代的历史方案 | 14 项；保留可查询，不再要求按旧布局验收 |
| 历史已测试 | 47 项；既有结果保持，不补造通过/失败 |
| 目录初始未测 | 347 项；当前初始未测 333 项 |
| 本批新增 | BI-H01～BI-H14、BI-M01～BI-M29、BI-C01～BI-C06，共 49 项，全部待人工；50 个新标记含保留 GU-28 |

| 优先级与范围 | 现有编号/依据 | 人工完成标准 |
|---|---|---|
| P1 · 中英文按钮与迁移 | BI-H01～BI-H14、BI-M01～BI-M29、BI-C01～BI-C06 | 逐热盒/菜单检查中英切换、术语、完整文字、齿轮和灰项原因；100%/150% 与低窗口保持 18px/既有交互。另核对保存重启、旧 locale 回退、数据名称及内置 Rigify；记录实际版本，自动化不代替手感和完整人工验收。 |
| P1 · GUI 新入口/持键/取消 | GU-01～GU-13 | 用包含本批原生代码的新构建验证；按清单记录实际释放顺序、目标变化、显示缩放和一次 Undo。 |
| P1 · 建模灰项与热盒重复唤出 | GU-20～GU-21 | 无对象或错误模式时能查看原因，灰 Extrude 不预览错误原生子菜单；W/E/R 保持按下时再次 LMB 从根目录开始。原生可用内容、选区和取消行为保持。 |
| P1 · 极低窗口说明避让 | GU-22 | 检查说明全文及背板与所有菜单零交叠；无完整空白时隐藏，扩大窗口后恢复；菜单文字、布局、命中、选区及取消保持。 |
| P1 · Blender 主干兼容 | GU-23～GU-25 | 在新 5.4 包检查菜单原生入口、持键/文件窗口、Rigging 与旧场景副本；记录实际结果，不覆盖原场景。 |
| P1 · 热盒下方列表尺寸 | GU-28 | 在 100%/150% 与低窗口检查 18 逻辑像素伴随列表及级联的全文、可读性、状态/齿轮、命中与持键重复唤出；方向按钮、Views、普通菜单保持原尺寸，完整显示和底部避让保留。GU-27 旧 16 像素方案仅保留历史。 |
| P1 · 插件键位冲突诊断 | [IN-01～IN-03](compatibility/2026-10-11-input-diagnostics-acceptance.md) | 互斥模式不误报，真实模式/共享视图冲突仍提示，清理临时条目后恢复；不修改其他插件或用户键位。旧 9 月 17 日 Skin 包不含修复，不能用它验收本项。 |
| P1 · Rigging 布局与生命周期 | RG-07、RG-08、RG-14 | 两种键位、旧文件 Load UI、原生添加、改名/复制/保存重开，以及含用途标记的活动和非活动副本删除；剩余布局完整且无错误。 |
| P2 · 已交付蒙皮与权重 | RG-09 至 RG-13、RG-15 至 RG-20 | 保留既有待测状态；涉及当前菜单改动时核对占位、参数和可达性，真实变形/权重及 Undo 按原清单独立验收。 |
| P2 · 内置 Rigify 回归 | RG-01 至 RG-06 | 普通/工厂启动、生成与重开、旧偏好、禁用 Feature Set、原生设置和重载；生产角色变形与第三方骨架扩展仍需真实样本。 |
| P1 · 热盒实体鼠标与显示 | G、L、VR、K、FM、MT 等现有待测项 | 在实际缩放、单/四视图和用户布局下检查间隔、误触、原位取消、边缘完整显示与反复唤出。历史极小空间限制需在当前构建复核，不能拿旧失败直接判当前有缺陷。 |
| P1 · 建模与动态菜单 UI；功能结果另记 | M3、D、O、OM、MB-36 至 MB-41 等当前有效项 | 当前先验证菜单归属、参数齿轮、资产/插件入口与大量动态内容的高度；原生结果和撤销沿用原验收项，不能以菜单可见代替功能验收。 |

固定菜单与受测窗口通过，不证明任意动态资产、插件数量或高 DPI 下都不会出现长菜单问题。验收时记录构建标签、操作、显示缩放、实际结果和必要截图；失败应保留，不通过修改清单来消除失败。

[公开测试页](https://angelhob.github.io/AxisMeld/)的勾选只存当前浏览器，不自动跨设备同步或提交维护者。更换电脑前导出 JSON 备份；本地保存不等于已发 GitHub Issue。详见[门户说明](../tools/testing_site/README.md)。

## 已修复，保留回归但不再列为开放问题

- 极低窗口没有完整说明横带时仍画回菜单上：现按实际菜单边缘寻找二维空白，重新测量全文；无处容纳时隐藏，扩大窗口后恢复。实际 GUI 使用悬停前菜单截图验证全文、背板零交叠及菜单文字完整，GU-22 待人工。

- Modeling 原生灰项缺少模式/对象/视窗说明、无活动对象时灰 Extrude 悬停访问空对象：不适用入口现用带原因的灰按钮，保留静态条目及 UV/Modifiers 顶层内容；有效原生宿主、参数、poll 和插件回调保持，GU-20 待人工。
- W/E/R 持键时重复 LMB 唤出残留旧伴随菜单路径：每次 stroke 结束同步清理伴随路径，下次从根目录开始，真实 GUI 与既有工具/History/生命周期回归通过；GU-21 待人工。

- Space → File 新文件窗口残留松键泄漏：精确 token 绑定原生确认链与对应接收窗口，7 个实际 File 流程已通过；完整批次和发布状态见本页开头。取消不加载场景或保存目标文件，失焦/窗口销毁清理独立验证，GU-13 保持人工待测。
- Object Mode/Mesh 互斥模式插件键位冲突误报：本批只修提示作用域，仍报告共享 3D View/工具 map 的潜在冲突；针对性审计、输入及真实 RNA 验证见本页开头。新 GUI preview 已包含修复；IN-01～IN-03 保持人工待测，9 月 17 日旧包不适用。
- Rigging 默认资产缺少原生窗口关系而导致工厂启动失败：已修复并重新构建。
- 无对象时灰色 Edit Bones 菜单被悬停预览而读取空对象：无效入口现用灰标签，不创建可预览宿主。
- 本地对象使用链接只读 Armature 数据时 Pose、IK 和绑定目标被整组禁用：已按对象/数据写入边界修复。
- 带自定义属性的工作区删除时 Screen 用户被二次递减：已先清除自身引用，再释放该用户，完成新构建生命周期回归。
- 热盒五行横向间隔、Tool Header/侧栏遮挡及多个 Maya 标签误绑问题：相应修复已记录；继续保留人工手感及场景回归，不沿用旧报告把它们重新标成开放缺陷。

这些关闭依据是[修改日志](CHANGELOG.md)、[Rigging 设计验收](development/2026-09-17-rigging-workspace.md)、[四视图布局约束](development/2026-09-14-hotbox-reference-contract.md)和[菜单语义审查的实施回执](development/2026-09-14-maya-menu-binding-review.md)。自动检查、实际 GUI 样本和人工验收仍分别记账。

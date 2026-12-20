# 主界面与建模交互开发预览 · 2026-12-20

对应分支 `axismeld/phase-2a`。本页保留[上一版](2026-12-19-interactions.md)以后的可复查记录。使用独立 Windows 桌面、临时配置和自建场景，按顺序运行图形宿主。所有运行记录按各自编译或脚本版本解读。早期成功项目只在受到后续修复影响时复跑。

## 五个云服务命令已经删除

- Flow Wedging 的新建作业、作业监视器和 Flow 网页监视器，以及“生成”里的 Character Generator、ReCap 项目入口。移除空的分组与 ReCap 的 Autodesk Drive、Forma Data Management 位置选择器。保留原始 Maya 采集数据与识别旧配置所需的标识。
- F2 到 F6 五套菜单、热盒目录、命令分派和工具架已移除这些入口。实测中英文空格与右键开关，“生成”仍显示本地绘画效果。F2、F3、F4、F5、F6、F2 来回切换，场景、工作区、视角、选择与活动项不变。
- 旧架按标识过滤。使用真实宿主加载模拟的旧架，重名为 ReCap 的本地移动按钮、右键、双击、重复分隔符和相邻“选择全部”均保留。读入不改原文件，编辑后备份保留原字节，重新载入成功。只含退役入口的页签仍在。单元检查另覆盖配置版本 1 至 4、单页导入和非法标识拒绝。
- 删除只针对依赖 Autodesk 云服务的操作。[肌肉的两个绑定修复](../development/2026-12-20-bindrepair.md)与[两个抖动缓存](../development/2026-12-20-jigglelinks.md)仍缺少对应逐点状态或独立缓存。MotionMaker 缺专用本地模型。这五项及此前三个“保留子级”按原决定保灰。见[服务范围](../development/2026-12-20-cloudretire.md)。

## 已运行的交互路径

| 原编号或范围 | 观察结果与证据入口 |
| --- | --- |
| O-01、D-01、BI-H01 | 修复两个窗口动作未登记导致的整份菜单拒绝。真实窗口中英文打开，法线列表回中心后可改选，边界停留在释放前不误选。核对点、边、面的参数入口，不能据此认定每个齿轮都已提交过数据。参见 `entry_menus`、`list_center_return`、`component_options`、`nested_edge_dwell`、`components`。 |
| TS-08、D-03 | 多切割靠近端点的 10% 预览质心与实际落点相差约 0.53 像素。已画线后连续两次 Ctrl+D，副本保持未切割形状，继续画线后 Q 只提交原件，一次撤销与重做覆盖本次编辑。Esc 丢弃草稿保留已生成副本，逐段撤销与 Shift 等分另查。 |
| 快捷键与工具 | 方向键跳过隐藏或不可选物体，逗号与句号跳关键帧，Alt 组合逐帧。工具交接与切换分别有 23、35 条通过记录。圈选转多切割、改键、插件冲突、原生预设、手柄按下和松开均有覆盖。切割、Shift＋右键挤出、输入位移和 W 的连续操作能分别撤销和重做。 |
| RET-02、RET-18 | 视图与拍屏几何过滤分别开启，拍屏覆盖关闭再开启会恢复上次选择，第二窗口保持原值。检查视口 HUD、底部反馈、关闭状态栏及 UV 编辑器闭合时的接缝显示。此处未渲染视频。 |
| RET-14、RET-19 | 通道数值 40 例含锁定、驱动、活动项和多选。确认上下分区常驻、调整分隔、短栏与独立滚动，通道与属性竖签拖出、停靠和重开，活动层、选行、右键及撤销。名称、圆圈和可见性按各自作用检查。 |
| RET-23 | 工具架 Ctrl＋Shift 点击与中键拖入、分隔删除、末行移除、隐藏页签、旧历史命令、页顺序、导入导出和冲突拒绝。工作区独立交换、取消、移除和菜单联动。 |
| 建模 | 六种交互创建、连续放置和取消。按类型与按材质选相似、单边拖焊与已选目标拒绝、混合闭壳倒角保护。环切用命令和真实鼠标分别覆盖独显条带、断开区域、多物体与普通编辑。两点弧、三点弧、编辑点曲线、放样、偏移、曲线曲面拆分、反向、闭合、缝合、权重与转换在自建场景运行。 |

## 热盒边界和立即退出

- BI-H01，早期截图检查按三维视图裁剪，漏掉能在整个窗口绘制的最后几行。调整为按实测背景和标签定位，保持标签与释放结果的检查。修正后检查物体、创建、组件、面与 W 在两个低位的位置、56 行两列列表、二倍界面缩放时四格视图中的 Q/W/E/R。八个贴边方向组及原始视窗命令分派均通过。测试为单显示器内的缩放，不能推断跨屏效果。
- RET-14，`channel_inputs` 首次完成操作断言后退出错误为 `0xC0000374`。开启 `--debug-memory` 时报告重复释放。定位到折叠拖动在释放左键时已清理，下一次事件分派前退出又清理一次。[R897](../development/2026-12-20-queued-ui-release.md) 修正退出和选择性批量清理两条路径。保留活跃处理器的回调。重新编译后普通 Release 和开启内存检查的同一场景均正常退出，退出码 0。独立 C++ 程序补齐日志初始化后，含两种清理路径的 3 个用例均通过。未对官方发行程序复现下结论。
- 本次增量 Release 在本地 `fe2a63935bd` 工作树（对应公开代码 `36603636c7b`）编入 R897 的事件系统修改。后续只改了独立测试、文档和脚本空行。程序 SHA-256 为 `977384154138a0f3f9e6db77ce0da8275237a65be1b8aaa59e8e0dd5bf3ba7ec`。预览仅从新安装目录筛选，排除诊断程序及旧构建件。

## 数量的边界

- 使用 `tools/axismeld/menu_progress.py` 的 `by-source` 输出。4,302 个操作来源中 3,372 个全部接入，34 个部分接入，896 个尚未接入。主界面、交互和建模登记的 3,272 项均有入口。场景装配的三个旧扩展登记合并至“创建”下同名命令和选项，保留顶栏与空格热盒。
- 其余 930 个部分或未接入项分为其他专业菜单 774、UV 81、格式 67、按决定保灰 8。统计不涵盖纯键位、拖动体验或每一种工程状态。
- 早期隔离窗口检查 1,482 个注册命令的 1,506 次操作器绑定、590 个不同操作器、1,510 个参数、758 个静态和 1 个动态枚举。属于实际程序注册核对，不代表逐个运行命令或逐个生成几何。原生热盒的 103 个布局、30 个模型和 30 个状态检查按受影响的失败项复跑后归并，保留首次差异。

## R900 独立预览实测

[程序对应源码 fd76beaccc8](https://github.com/AngelHob/AxisMeld/commit/fd76beaccc80e7f56f44e7db0dedeea33879b127)。Windows x64，独立便携目录，现有安装、注册表和用户启动配置不变。R900 是本地开发预览编号，公开下载仍对应 Selection。没有制作新的安装包或签名。两枚建模图标按现有约定改为普通 Git 二进制存储，内容逐字节核对。更新交付清单与说明中的源码地址，程序二进制不变。

- 校验新安装目录和预览目录。比对 1,636 份脚本和 930 项资源，清单列出 7,283 个文件，含清单共 7,284 个。顶层只有一个可执行文件 `AxisMeld.exe`。测试后 `portable` 仅保留说明。
- 该 EXE 在单独的 Windows 桌面以新配置启动，未指定 `--factory-startup`。验证首帧、默认布局、键位和偏好设置中的兼容入口。另一次启动依次运行 `cloud_ui` 和 `channel_inputs`，切完菜单后折叠修改器立即关闭，退出码 0。三次检查都只向临时配置写入。
- Ctrl＋F 的 `cloud_search` 也返回 0。“Create New Job”首次断言失败，截图显示命中本地网络渲染和创建关节的近似名称。“ReCap”也会模糊匹配其他本地路径。五项命令按原菜单限定核对后均无相应结果，直接查“Flow Wedging”也没有结果。正向对照“Select All”可见，Esc 后场景未变。搜索中部分长路径会挤压右侧的操作名称，需单独跟进。
- [人工清单](2026-09-14-manual-test-ledger.md)沿用 MS-01、BI-H01、RET-03、RET-14。保留 572 个编号、历史步骤和原有手工状态。网站继续指向已发布的下载，新增条件只对标明的开发版适用。

## R902 至 R908 · 搜索、面板和网格

- MS-01。初次英文搜索 recap 时，右边界约在 x=1459，图标却出现在 x=1468。R902 优先保留动作和键位。R906 的中英文窗口用空结果与实际结果对比，弹窗右边界外新增的文字和图标像素均为 0。完整名称、模糊匹配和可点击区域仍保留。Ctrl＋F 的五条云命令检查通过。
- RET-18。搜索 Frame Selected 曾先出现顶点颜色打键，首次加别名又命中相邻的相机按钮。修正作用域后，Esc 保持视距 50，回车聚焦令视距小于 10。在网格内取消细分维持 8 点，执行后 26 点，撤销后 8 点。另核对控制台、信息窗口、分屏、四视图及无 3D 视窗时的全局搜索。
- 首次切换四视图后曾因失效的输入框来源取消提交。R905 重新编译后，逐次按回车检查实际收到命令的窗口、视区和画面，覆盖默认格、登记另一活动格、合回单格。附加检查发现中文输入“全选”曾命中“体积”。R907 加入完整的本地化命令名。实际回车选中 3 个物体，编辑模式在中文界面输入 Select All 选中 8 个顶点。菜单离线检查更新了 Blender 接口模拟、6 个静态空目录与饼菜单的预期，30 项通过。该检查没有执行渲染或插件。
- 通道盒和属性编辑器的中英文竖签共 8 条返回记录，含同组非活动签、Esc 和原宽度恢复。面板 Trax 的热盒快照与分派、锁定拒绝及当前区返回通过。大纲反查初次选到了视口选择的命令。R908 仅修正测试按键顺序，保留菜单最末的框显行。在大纲右击立方体，以相机为活动项，单集直接定位，多集可 Esc 取消，搜索 Zircon 后回车定位且视口选择未变。
- 在独显网格中运行环切，核对切前、切后、撤销、重做和滑移的面、属性、贴图坐标和选择状态。后台另验合并为 16 个顶点及来源改变时拒绝、转换预览失败回滚、轮廓打孔副本与倾斜拒绝、边链转曲线与分叉拒绝。后台路径只检验逻辑与数据。以上均未改用户工程。

## R908 独立预览与 R909 焦点检查

[程序对应源码 ef1d5915b14](https://github.com/AngelHob/AxisMeld/commit/ef1d5915b14e3c519e3fa2b85663c33f816e9e93)。Windows x64 增量 Release 包含 R905 的原生修复和 R907 的脚本。EXE SHA-256 为 `edcf945514d3bb52f152bdbe215be9f1ccd472fac253164cb7cd3a0c90b18ffa`。R908 更新大纲测试定位，R909 只新增可单独选择的侧栏测试与记录。原有 R900 目录和系统安装保持原样。

- 新建安装树与便携目录，校验 1,636 个脚本及 930 项资源，顶层仅 AxisMeld.exe。独立运行副本中的 7,283 个清单条目逐一比较大小与 SHA-256，另比对清单本身，共 7,284 个文件。没有把运行产生的缓存带入初始预览目录。
- 运行副本未使用 `--factory-startup`。在隔离配置、中文界面和专用桌面下，鼠标分别放在原生 Item、临时注册的第三方面板、大纲上，按 W、E、R、Ctrl＋A 检查活动工具与页签，三组通过。未发生前台切换。此检查仅覆盖按键焦点，未证明任意插件都兼容。
- 公开页面和开发目录保留各自已有的手测步骤。MS-01、RET-18、BI-H01、RET-03、RET-14 增加带适用版本的检查条件，572 个编号、17 个历史项及 47 条历史已测状态均保持原样。公开下载仍为 Selection，未打包 R908 安装程序。

## R910 至 R912 · 插件实例和参数格

- R910 在 R908 运行副本注册临时实例及固定面板。首次预检使用了不适用的 RNA 查询，改用 `bl_rna_get_subclass_py` 后，分别点击第一、第二实例的子按钮，只改变目标项。加入第三项、移除第二项后显示第一及第三项。分隔位置和下层内容保持不变。未实现或验证测试插件的手动重排。
- R911 在建模页按 Ctrl＋F，中文全选显示“选择 → 全部”。回车分别选中三个物体和八个顶点。中英文搜索结果的图标、动作与键位保留在结果框内。保留其他菜单集的搜索路径。
- R912 通过菜单搜索 `CreatePolygonCubeOptions`，显示“立方体 · 选项”。中文界面回车后按 Esc，物体数不变。英文界面确认生成一个 8 点立方体，一次撤销恢复原场景。只改变搜索中的标题，原菜单仍是图标按钮。仅核对所列操作。

## R912 独立预览

- [程序源码](https://github.com/AngelHob/AxisMeld/commit/06768650ba6196085f759627323832777731d1bb)。Windows x64 新目录安装，保留 R905 后的原生程序。SHA-256 为 `edcf945514d3bb52f152bdbe215be9f1ccd472fac253164cb7cd3a0c90b18ffa`。审查 1,636 个脚本、930 项资源，运行副本按清单核对 7,283 个文件和清单本身。
- 在运行副本上按 Ctrl＋F，完整的 Flow、角色生成器、ReCap 菜单查询均无云服务结果。单独输入 Create New Job 仍可模糊匹配本地 Backburner 和创建关节，recap 仍可返回相机等本地结果。原有完整路径“Flow Wedging Create New Job”和“Generate ReCap”与无结果状态一致。
- 底部搜索在同一副本完成物体聚焦与取消、编辑网格细分 8 → 26 点和一次撤销、四视图切换与合回、独立控制台和信息编辑器、没有三维视图时的原生全局搜索。未更新公开安装包。

## 复查与边界

在 Windows 用独立配置运行。下列入口分别使用新的输出目录，图形程序串行启动。只复查发生变化的入口。历史未验项按[原清单](../development/2026-12-19-interaction-worklist.md)保留。

```powershell
python -B tools/axismeld/quickcheck.py --only axismeld_cloud_retirement_test validate_site
python -B tests/python/axismeld_cloud_legacy.py --blender $exe --output "$out/legacy"
python -B tests/python/axismeld_r3_window.py --blender $exe --output "$out/menu" --only cloud_ui
python -B tests/python/axismeld_r3_window.py --blender $exe --output "$out/search" --only cloud_search
python -B tests/python/axismeld_r3_window.py --blender $exe --output "$out/input" --only channel_inputs
python -B tests/python/axismeld_status_search.py --blender $exe --output "$out/status"
python -B tests/python/axismeld_r3_window.py --blender $exe --output "$out/names" --only search_spacing search_selection
python -B tests/python/axismeld_r3_window.py --blender $exe --output "$out/instances" --only channel_instances
python -B tests/python/axismeld_r3_window.py --blender $exe --output "$out/gears" --only search_options
python -B tests/python/axismeld_sidebar_return.py --blender $exe --output "$out/tabs"
python -B tests/python/axismeld_sidebar_focus.py --blender $exe --output "$out/focus" --other-areas
python -B tests/python/axismeld_r3_window.py --blender $exe --output "$out/trax" --only panel_trax
python -B tests/python/axismeld_outliner_sets.py --blender $exe --output "$out/sets" --language zh_HANS
python -B tests/python/axismeld_loopcut_attributes.py --blender $exe --output "$out/attributes" --case isolated
```

仅在副本上试用。Maya 布局保存会清除有 UV 的本地可写网格接缝，包括隐藏与共享数据。关闭 UV 编辑器只改变接缝显示。未对客户资产、全部插件或 Maya、3ds Max 格式往返作出通过结论。整包升级、长测、不同 DPI 显示器间的实际拖动和驱动风险继续记录在[整包清单](2026-12-18-deferred-package.md)与[待验场景](../development/2026-12-19-interaction-worklist.md)。

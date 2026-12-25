# AxisMeld 整体规划与路线图

## 2026-12-25 · 0.1.10

按 [GitHub 反馈流程](development/2026-12-25-github-feedback.md) 接续开发。当前下载页不再提供手动验收。参见 [UV 壳修复和命令](development/2026-12-25-api-uv-shell.md) 与 [Windows 验证](compatibility/2026-12-25-0.1.10-windows.md)。下方各条对应历史版本。

[主界面与建模接手指南](development/2026-12-20-workflow-guide.md) · [当前问题](CURRENT_ISSUES.md) · [待验场景](development/2026-12-19-interaction-worklist.md)

## 2026-12-22 · R942 Windows 0.1.2 公开试用

[安装包与便携 ZIP](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-0.1.2-preview) · [测试与反馈](https://angelhob.github.io/AxisMeld/) · [程序、安装器与校验值](compatibility/2026-12-22-0.1.2-windows.md)。公开下载按 R941 的两份源码记录核对，后续试用成品使用新版本号。

## 2026-12-22 · R940–R941 本机验收

[0.1.2 成品记录](compatibility/2026-12-22-0.1.2-windows.md)覆盖大纲、Common、变换手势、插件、曲面示例、安装和升级。下一步优先补真实鼠标和数位板、混合 DPI 跨屏、正式插件与生产工程。继续串行使用 GPU，不把旧版长测结论移到新版本。

## 2026-12-21 · R937 0.1.2 交互与数据边界

完成[本轮复查](compatibility/2026-12-21-0.1.2-review.md)。R938 与 R939 已合入大纲对象层级与 Common 集合管理，完成[个人布局、视口和原生输入复核](development/2026-12-22-common-integration.md)。按合并后的提交构建与验收，沿用原编号与人工状态，保留 0.1.1 公开入口。

## 2026-12-21 · R936 发布 Windows 0.1.1

- [安装包与便携版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-0.1.1-preview) · [复验与成品清单](compatibility/2026-12-21-0.1.1-windows.md) · [界面与交互](development/2026-12-20-interaction-index.md)。新问题请注明 0.1.1、工作区、布局锁状态与操作顺序。优先补实际双屏拖动、生产插件和用户工程。下次试用版提高版本号。

## 2026-12-21 · R925 发布 Windows RC6

- [Windows RC6 下载与 SHA-256](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.21-rc6-preview) · [开始升级](compatibility/2026-12-21-selection-upgrade.md) · [实际运行与风险](compatibility/2026-12-20-windows-rc.md)。对新问题记录版本、布局、触发行为与输出。优先补当前用户工程和设备的差异，既有证据仍有效时不重跑。

## 2026-12-21 · R924 主界面与建模 RC6 整包验收

- [主界面与建模 RC6](compatibility/2026-12-20-windows-rc.md)达到本次 Windows 试生产条件，四项长会话已完成。后续按变动范围和新增生产样本补证。关注压缩保存、真实输入设备、混合缩放、跨班次大工程和扩展组合。专业模块与原生 DCC 文件交换独立安排。

## 2026-12-21 · R923 工作区菜单宽度与工程验收

- RC5 完成 66 项主流程和 9 项补充。工作区弹层宽度已在隔离副本量取，下一包比对脚本和主程序后接续安装、升级、崩溃恢复与四项串行长测。

## 2026-12-21 · R922 修复恢复资产浏览器时的标题栏异常

- [R922](compatibility/2026-12-20-windows-rc.md)解决工作区预设切换中资产浏览器参数尚未就绪的绘制错误。重新生成相同核心的候选包，保留个人工作区保存与重启证据。下一步补预设切换和实际页签激活，再完成工程、插件、安装与串行长测。

## 2026-12-21 · R921 旧工具架兼容与升级审查

用 Selection 原始配置核对工具架、个人按键、行业兼容和插件。升级旧工具架时保留已保存的曲线手柄快捷入口。后续依[整包验收记录](compatibility/2026-12-20-windows-rc.md)核对最终脚本清单、同包运行、工程保存恢复、长测与部署，不重置已通过的单项。

## 2026-12-21 · R920 搜索确认与原生编辑器窗口

[主界面和建模补验](compatibility/2026-12-20-rc-supplement.md)已进入[整包阶段](compatibility/2026-12-18-deferred-package.md)。已修复定向构建漏装、工作区工具可用性及搜索确认的跨实例状态。保留原始中断记录，新候选按版本核对包内脚本、原生编辑器、工程与插件、稳定性和升级卸载。

## 2026-12-20 · R913–917 分离菜单撤销和热盒松键刷新

主界面优先保障原生动作和历史。已修复分离菜单撤销和按键释放时的可用状态。延续五项云服务移除，四个肌肉项目和 MotionMaker 仍留灰。专业模块、UV 专项和格式往返继续独立安排。

## 2026-12-20 · R910–912 搜索路径、选项与通道盒实例

主界面和建模继续按入口变化逐项验证。搜索路径已按可见顶栏收集。R910 检查了多实例面板的点击与列表重建，插件自己的拖动重排和整包长测仍按原清单保留。

## 2026-12-20 · R909 · R908 便携目录与侧栏焦点检查

- 第三方页签的焦点检查可以[单独执行](development/2026-12-20-sidebar-focus-boundary.md)。后续优先核对同类实例面板和固定面板的共同滚动，保留跨屏和长测待验状态。

## 2026-12-20 · R902–R908 · 命令搜索、四视图与大纲操作

- 使用[四视图命令来源](development/2026-12-20-quad-command-redraw.md)和[命令名称](development/2026-12-20-selection-search.md)核对搜索。沿用 RET-18、MS-01 等现有编号。余项按[实测记录](compatibility/2026-12-20-interaction-preview.md)去重，暂缓专业模块、格式和整包长测。

## 2026-12-20 · R901 · 两枚图标随 Git 源码交付

- 编译交接先核对[图标和版本指向](development/2026-12-20-git-icons.md)。复用原有测试号与[开发版实测记录](compatibility/2026-12-20-interaction-preview.md)。

## 2026-12-20 · R900 · 本地交互预览与旧版工具架兼容

- 按[接手指南](development/2026-12-20-workflow-guide.md)阅读 R900 的运行记录。搜索长路径会挤压操作名，后续优先核对。专业模块和工程交换保持现状，整包长测沿用原计划。

## 2026-12-20 · R895–R900 · 修复折叠后退出，复核层、拍屏和热盒边界（逐项验证）

- [R900 交接](development/2026-12-20-interaction-handoff.md)只从新安装树准备独立预览。依[实测记录](compatibility/2026-12-20-interaction-preview.md)延续原编号，优先未覆盖的实际操作。设备、长时间使用、专业模块与跨软件工程按原范围分开。

## 2026-12-20 · R885–R894 · 多切割中的复制、工具交接和旧工具架兼容（逐项验证）

- [按键原值](development/2026-12-20-modal-original-key.md)和[虚拟时间](development/2026-12-20-virtual-time-poll.md)修正工具交接。[云服务退出](development/2026-12-20-cloud-ui-checks.md)有隔离宿主和旧工具架读回记录。验证区分真实交互、注册可用和历史未验范围。

## 2026-12-20 · R875–R884 · 恢复首次启动、热盒和多切割首点吸附（逐项验证）

- [宿主检查](development/2026-12-20-firsthost.md)、[热盒读取](development/2026-12-20-hotbox-read.md)、[首点吸附](development/2026-12-20-knife-firstpoint.md)与[通道数值](development/2026-12-20-channel-row-target.md)已有针对性结果。继续核对多切割中的复制、K 键交接、停留与工具架。

## 2026-12-20 · R870–R874 · 编辑器编译和边环保护（逐项验证）

- [迭代器与编辑器](development/2026-12-20-nativeincludes.md)、[网格](development/2026-12-20-meshcompile.md)、[视区](development/2026-12-20-viewcompile.md)和[操作保护](development/2026-12-20-loopvalence.md)与原生构建同步。

## 2026-12-20 · R866–R869 · 主界面快捷键与热盒（逐项验证）

- [键图](development/2026-12-20-regeneratekeys.md)、[场景装配菜单](development/2026-12-20-assemblymenu.md)、[视区雾效](development/2026-12-20-fogdefaults.md)及[中文缺项](development/2026-12-20-localizedrows.md)已进入逐项验证。

## 2026-12-20 · R863–R865 · 首版输入、译表和 RNA 修复（逐项验证）

- [入口修复](development/2026-12-20-entryrepairs.md)后开始逐项验证。按菜单原始来源，删除五个云端条目后共 4,305 项，3,375 项已接入，34 项部分接入，896 项未接入。主界面与建模范围 3,275 项均有路由。明确保灰的 8 项独立计入未接入。当前按首版范围检查宿主。

## 2026-12-20 · R859–R862 · 热盒选项上架、跨屏停靠及云端入口移除（开发中）

- [云服务范围](development/2026-12-20-cloudretire.md)更新后，保留的五个非等价功能不进入本期开发范围。[旧工具架](development/2026-12-20-retiredslots.md)、[参数格](development/2026-12-20-shelfhotoptions.md)及[停靠](development/2026-12-20-dockreturn.md)进入本轮逐项验证。专业、UV 与格式专题后置。

## 2026-12-20 · R852–R858 · 工具架参数格、菜单折返和选区（开发中）

- [工具架选项](development/2026-12-20-shelfsource.md)、[边缘重排](development/2026-12-20-shelfscroll.md)、[标记子环](development/2026-12-20-popupedge.md)与[通道盒](development/2026-12-20-channeldrag.md)进入待验清单。按[原始菜单分组](development/2026-12-20-originprogress.md)，主界面、交互和建模 3,285 项中已接入 3,278 项，余 7 项。

## 2026-12-20 · R845–R851 · 笔刷大纲、层弹窗与 VR 视图过滤（开发中）

- [笔刷大纲](development/2026-12-20-brushselection.md)、[分布求解参数](development/2026-12-20-solverassign.md)、[层弹窗](development/2026-12-20-channelcontext.md)与[插件拍屏](development/2026-12-20-pluginblast.md)限已识别的原生子集，未运行验收。

## 2026-12-20 · R838–R844 · 拖放预览、热盒标题与键盘交接（开发中）

- [插入预览](development/2026-12-20-shelfdrop.md)、[键盘交接](development/2026-12-20-toolswitch.md)、[热盒悬停](development/2026-12-20-hotkeylabels.md)以及[网页目标](development/2026-12-20-servicepages.md)待宿主验收。

## 2026-12-20 · R831–R837 · 肌腹修形、原生蒙皮与碰撞组（开发中）

- [双端修形](development/2026-12-20-muscleshapes.md)、[蒙皮](development/2026-12-20-muscleskin.md)、[相对位置](development/2026-12-20-musclerelative.md)和[归档范围](development/2026-12-20-muscleunlink.md)均是原生子集。[抖动缓存](development/2026-12-20-jigglelinks.md)不映射到整份删除。

## 2026-12-20 · R824–R830 · 表面基准、形变着色与独立骨架链接（开发中）

- [表面重绑](development/2026-12-20-musclerest.md)、[细分前挂点](development/2026-12-20-smoothattach.md)、[静态骨架](development/2026-12-20-jointunlink.md)与[弹簧清理](development/2026-12-20-dynamiclinks.md)已定适用范围，保留宿主验收。

## 2026-12-20 · R823 补充 · 球体绘制参数格和菜单进度（开发中）

- R823 以原行与正文、参数格去重，主界面、交互与建模 4,336 项中接入 4,297 项，剩 39 项。全项目 5,365 项中接入 4,401 项，部分接入 34 项，未接入 930 项。相比 R780 补齐旧项 58 项，新增登记 27 项，不含交互验收。

## 2026-12-20 · R818–R823 · 动作快照、笔画网格和分布驱动（开发中）

- [动作快照](development/2026-12-20-animshots.md)、[球体预设](development/2026-12-20-scriptpaint.md)和[网格岛分布](development/2026-12-20-distributiontype.md)按子集开发。[菜单进度](development/2026-12-20-menuledger.md)分清入口覆盖与宿主验收。

## 2026-12-20 · R809–R817 · 主窗上下文、键位明细与碰撞开关（开发中）

- [可用工具查询](development/2026-12-20-toolboxfocus.md)、[快捷键占用](development/2026-12-20-keyconflicts.md)、[可见页签](development/2026-12-20-tabreveal.md)、[物理碰撞](development/2026-12-20-physicscollisions.md)和[流体发射系统](development/2026-12-20-sphcleanup.md)保留宿主验证待办。

## 2026-12-20 · R800–R808 · 主窗选择、热盒浏览和页签插入（开发中）

- [页签插入](development/2026-12-20-layouttabs.md)、[组件输入](development/2026-12-20-statusselection.md)、[姿态骨调整](development/2026-12-20-channelsteps.md)和[热盒目录穿行](development/2026-12-20-hotboxaim.md)已落源码，随首版统一验收。

## 2026-12-20 · R792–R799 · 骨架顶点拟合与独立形变副本（开发中）

- [顶点拟合与第三方来源](development/2026-12-20-vertex-learning.md)、[采样和确认](development/2026-12-20-vertex-operator.md)、[材质解绑](development/2026-12-20-materialdetach.md)、[接近修形](development/2026-12-20-smartcollision.md)均待宿主验收。[插件分类过滤](development/2026-12-20-displayplugins.md)继续保灰。

## 2026-12-20 · R781–R791 · 笔画副本、蒙皮控制与分布实例（开发中）

- [回弹](development/2026-12-20-inkspring.md)、[圆管](development/2026-12-20-inpainteffects.md)、[方向](development/2026-12-20-muscledirection.md)、[刚体](development/2026-12-20-mashdynamics.md)与[缓存](development/2026-12-20-musclecache.md)已列入后置验收，保留所有既有入口。

## 2026-12-20 · R780 补充 · 保留清理活动组入口（开发中）

- 按菜单原行 ID 和正文、参数格去重，R780 的主界面、交互和建模在 4,309 项中接入 4,215 项，剩 94 项。全项目 5,338 项中全部接入 4,316 项，部分接入 34 项，未接入 988 项。仅用于排开发顺序，不代表生产验收或独立功能数。

## 2026-12-20 · R766–R780 · 原生表面绑定、蜡笔预览与缓存（开发中）

- [绑定范围](development/2026-12-20-muscle-menu.md)、[选择与历史](development/2026-12-20-muscle-history.md)、[蜡笔预览](development/2026-12-20-strokepreview.md)、[PC2](development/2026-12-20-mashcache.md)均保留原有入口，待统一验证。

## 2026-12-20 · R758–R765 · 蜡笔生成、简单表达式和几何缓存（开发中）

- [蜡笔](development/2026-12-20-ink-controls.md)、[简单表达式](development/2026-12-20-expressionview.md)、[合并采样](development/2026-12-20-cachemerge.md)与[缓存历史](development/2026-12-20-cachehistory.md)已接入开发分支，运行验证后置。

## 2026-12-20 · R750–R757 · 集合资产公开控件、快速绑定、褶皱及模拟显示（开发中）

- [公开控件](development/2026-12-20-asset-controls.md) · [快速绑定](development/2026-12-20-quickrig.md) · [褶皱](development/2026-12-20-wrinkle.md) · [模拟显示](development/2026-12-20-simulationview.md)　采用原生数据与工程内引用，发布参数时保留旧值。

## 2026-12-20 · R736–R749 · 原生分布编辑、转换及按类型清理（开发中）

- [原生转换](development/2026-12-20-native-conversion.md) · [分布编辑](development/2026-12-20-distribution-ui.md) · [绑定权重](development/2026-12-20-prune-groups.md)　扩展已具备相近原生能力的菜单，位点与文件功能分开记录。

## 2026-12-20 · R719–R735 · 补齐布局、组件中心、变形与缓存入口（开发中）

- [菜单接线](development/2026-12-20-correction-menu.md) · [缓存](development/2026-12-20-cache-menu.md) · [四种布局](development/2026-12-20-workspace-modules.md)　工作区、变形与缓存先落地原生流程，专用插件功能保留说明。

## 2026-12-20 · R700–R718 · 控制物体过滤、可确认的清理与顶点色照明（开发中）

- [视区与生成控制](development/2026-12-20-review-controls.md)和[按类型清理](development/2026-12-20-confirmed-cleanup-menus.md)接入源码。保留旧入口，整合验证统一后置。

## 2026-12-20 · R681–R699 · 集合资产、蜡笔、立体相机、骨端显示和可视变换烘焙（开发中）

- [组装和面板](development/2026-12-20-assembly-and-panel-entries.md)、[烘焙](development/2026-12-20-bake-keys-menu.md)、[骨端](development/2026-12-20-bone-size-menu.md)已登记。不能对应笔画显示百分比的功能继续保灰，原生和外部方案见[依据](development/2026-12-20-strokequality.md)。

## 2026-12-20 · R675–R680 · 拍屏的曲面控制元素与测量、视区其他物体、关闭镜像预览选项（开发中）

- [拍屏](development/2026-12-20-edit-playblast-menus.md)、[镜像预览](development/2026-12-20-unmirror.md)和[其他物体](development/2026-12-20-viewutilities.md)进入功能分支，延后验证。

## 2026-12-20 · R674 · 菜单接线进度与当前布局入口（开发中）

- [R674 入口统计口径](development/2026-12-20-menu-progress.md)区分接线、待处理和已决定的后置范围。

## 2026-12-20 · R670–R673 · “编辑 → 关键帧”的四个参数格（开发中）

- [四个关键帧参数格](development/2026-12-20-key-options-menu.md)沿用[原生粘贴](development/2026-12-20-pastetime.md)和[范围选择](development/2026-12-20-keyrange.md)，从[热盒选项](development/2026-12-20-keycells.md)与顶栏进入。

## 2026-12-20 · R669 · 恢复拍屏显示的热盒分组（开发中）

- [拍屏显示热盒](development/2026-12-20-playblast-hotbox-rows.md)与视区菜单共用注册表。

## 2026-12-20 · R665–R668 · 右键直接点选材质（开发中）

- [右键材质短列表](development/2026-12-20-rmb-material-shortlist.md)组合[原生分发](development/2026-12-20-materialrows.md)、[指派](development/2026-12-20-materialquick.md)和[原名与图标](development/2026-12-20-materialicon.md)。

## 2026-12-20 · R661–R664 · 大纲分隔方向与显示菜单（开发中）

- [大纲显示菜单](development/2026-12-20-outliner-content-menu.md)连接[切换分隔方向](development/2026-12-20-treeaxis.md)、[内容筛选](development/2026-12-20-treecontent.md)和[名称显示](development/2026-12-20-treens.md)。

## 2026-12-20 · R657、R659–R660 · 选中面的右键材质操作（开发中）

- [编辑面的右键菜单](development/2026-12-20-edit-face-material-menu.md)连接[材质复用](development/2026-12-20-faceshader.md)和[面材质属性](development/2026-12-20-edit-face-material-attributes.md)。

## 2026-12-20 · R655–R656、R658 · 大纲窗口布局与材质选择（开发中）

- [大纲窗口布局](development/2026-12-20-outliner-window-layout.md)使用[原生分栏](development/2026-12-20-treesplit.md)，并按[材质目标](development/2026-12-20-treematerial.md)说明原生命令作用。

## 2026-12-20 · R650–R654 · 大纲名称颜色、隐藏和多选定位（开发中）

- [大纲显示](development/2026-12-20-outliner-labels.md) · [对象设置](development/2026-12-20-outlineprops.md) · [显示树](development/2026-12-20-outlinetree.md) · [右键](development/2026-12-20-outlineobjects.md) · [F](development/2026-12-20-outliner-focus-key.md)。

## 2026-12-20 · R646–R649 · 大纲菜单、搜索和对象类型筛选（开发中）

- [大纲菜单](development/2026-12-20-outliner-main-menus.md) · [上方菜单行](development/2026-12-20-treeheader.md) · [对象类型](development/2026-12-20-treeshow.md) · [Ctrl 连选](development/2026-12-20-treecontrol.md)。

## 2026-12-20 · R642–R645 · 贝塞尔等长切线与独立长度（开发中）

- [等长约束与兼容](development/2026-12-20-bezier-length-mode.md) · [操作](development/2026-12-20-evenanchor.md) · [拖动](development/2026-12-20-evenmove.md) · [菜单](development/2026-12-20-beziermenu.md)。

## 2026-12-20 · R637–R641 · 创建与追加多边形的吸附和多切割重做（开发中）

- [建面](development/2026-12-20-polysnap.md) · [追加](development/2026-12-20-appendsnap.md) · [共享吸附](development/2026-12-20-draw-point-query.md) · [刀具重做键](development/2026-12-20-stroke-redo-map.md)。

## 2026-12-20 · R633–R636 · 热盒列表显示当前键位（开发中）

- [热盒快捷键](development/2026-12-20-hotbox-key-hints.md)沿用当前键图和原生绘制。D-07、BI-H01 后置。

## 2026-12-20 · R629–R632 · 未绑定命令按名称查找与按模式赋键（开发中）

- [未赋键命令](development/2026-12-20-unbound-keys.md) · [查找](development/2026-12-20-keysearch.md) · [新增键位](development/2026-12-20-keynew.md) · [工具架右键](development/2026-12-20-keyshelf.md)。

## 2026-12-20 · R625–R628 · 可视键盘试选单行快捷键（开发中）

- [可视键盘赋键](development/2026-12-20-hotkey-assign.md) · [判定占用](development/2026-12-20-keyoccupancy.md) · [单行改键](development/2026-12-20-keyrow.md)。

## 2026-12-20 · R621–R624 · 创建工具逐点重做（开发中）

- [逐点历史与共用按键](development/2026-12-20-point-history.md) → [创建多边形](development/2026-12-20-polygonredo.md)、[追加多边形](development/2026-12-20-appendredo.md)、[圆弧与曲线](development/2026-12-20-curveredo.md)。

## 2026-12-20 · R618–R620 · 四视图的当前画面与网格按钮（开发中）

- [四格来源](development/2026-12-20-quad-pane-source.md) · [活动画面](development/2026-12-20-activepane.md) · [网格](development/2026-12-20-panegrid.md)。

## 2026-12-20 · R616–R617 · 多切割画线中重做与调点撤销（开发中）

- [多切割历史](development/2026-12-20-kniferedo.md) · [笔画内快捷键](development/2026-12-20-cut-history-keys.md)。

## 2026-12-20 · R614–R615 · 建模工具包和步进模式中键（开发中）

- [中键切换](development/2026-12-20-stepclick.md) · [工具包](development/2026-12-20-stepkit.md)。

## 2026-12-20 · R607–R613 · W/E/R 独立步进吸附和浮窗来源（开发中）

- [独立步进](development/2026-12-20-transform-step-snap.md) · [浮窗来源](development/2026-12-20-tool-window-source.md) · [菜单同步](development/2026-12-20-snap-menu-contract.md)。已写入开发分支，编译与验收后置。

## 2026-12-20 · R605–R606 · Shift 拖动继承当前视图的吸附目标（开发中）

- [Shift 拖动](development/2026-12-20-shiftmagnet.md) 衔接[当前目标提示](development/2026-12-20-snapdiscover.md)。

## 2026-12-20 · R601–R604 · 从视窗和工具架分配个人标记动作（开发中）

- [个人菜单的视窗动作](development/2026-12-20-marking-viewport.md) 关联[列表分配](development/2026-12-20-marktoline.md)、[单项复制](development/2026-12-20-markitem.md)和[面板来源](development/2026-12-20-panelmark.md)。

## 2026-12-20 · R597–R600 · 个人标记菜单加入下方普通列表（开发中）

- [普通列表](development/2026-12-20-marking-list.md) 串联[编辑器](development/2026-12-20-markrows.md)、[原生布局](development/2026-12-20-markdraw.md)及[命令边界](development/2026-12-20-marktail.md)。

## 2026-12-20 · R593–R596 · 多切割可直接溶解鼠标下高亮的内部边（开发中）

- [多切割空闲入口](development/2026-12-20-multicut-edge-entry.md) 关联[边溶解](development/2026-12-20-knifeedge.md)、[高亮拾取](development/2026-12-20-knifehover.md)与[键图](development/2026-12-20-knifedel.md)。

## 2026-12-20 · R589–R592 · 多切割的栅格和顶点吸附延伸到普通放点（开发中）

- [多切割首点与按住吸附](development/2026-12-20-multicut-held-targets.md) 结合[候选](development/2026-12-20-knifetarget.md)、[短按](development/2026-12-20-knifehold.md)和[键位提示](development/2026-12-20-knifekeys.md)。

## 2026-12-20 · R585–R588 · 标记菜单独立文件与整页编辑（开发中）

- [标记菜单交换](development/2026-12-20-marking-menu-files.md) 记录文件内容、分项导入、个人页复制与当前视区动作。

## 2026-12-20 · R581–R584 · 投影中心与轴心吸附（开发中）

- [投影中心和轴心](development/2026-12-20-move-center.md) 记录原生体积投影的范围和多层差异。

## 2026-12-20 · R578–R580 · 画曲线时吸附，W 子环同步（开发中）

- [曲线放点](development/2026-12-20-curvesnap.md) 和 [W 左键吸附](development/2026-12-20-snaphotbox.md) 共用原生投影与当前视区目标。

## 2026-12-20 · R573–R577 · 当前视区的点击吸附（开发中）

- [状态行吸附](development/2026-12-20-status-snap.md) 记录按钮、视区状态、临时键和交互创建之间的优先级。

## 2026-12-20 · R570–R572 · 工具架内置工具的双击命令（开发中）

- [工具架双击命令](development/2026-12-20-shelf-double-action.md) 明确首击激活、第二击分发和文件版本边界。

## 2026-12-20 · R565–R569 · 通道盒下部的层名拖动与列宽（开发中）

- [层名调序](development/2026-12-20-layer-track-order.md) 区分视图顺序和 NLA 混合顺序，入口索引补到 R569。

## 2026-12-20 · R561–R564 · 显示层线框颜色（开发中）

- [显示层线框颜色](development/2026-12-20-layer-drawing-colors.md) 记录显式设色、叠加绘制及多路径的边界。

## 2026-12-20 · R556–R560 · 层菜单可批量指定播放显示，清空或移除层前列出影响范围（开发中）

- [层菜单批量操作](development/2026-12-20-playback-multiselect.md)与[删除计划](development/2026-12-20-deleteplan.md)已衔接[原生层级处理](development/2026-12-20-deletelayerop.md)。未对用户工程执行任何操作，验证后置。

## 2026-12-20 · R552–R555 · 显示层支持普通、模板和参考类型（开发中）

- [显示层类型](development/2026-12-20-layer-type-display.md)接入原生集合锁和视区线框，明确与播放列、原生布局及多集合路径的边界。后验清单单独保留。

## 2026-12-20 · R546–R551 · 通道盒形状数据与显示层播放开关（开发中）

- [形状与数据入口](development/2026-12-20-channel-shape-link.md)与[层播放显示](development/2026-12-20-layer-playback.md)已串接。仅完成开发，播放前后与跨视区验证留后。

## 2026-12-20 · R542–R545 · 通道盒可编辑贝塞尔锚点、复制坐标格和查看形态键（开发中）

- [贝塞尔锚点](development/2026-12-20-bezierpoints.md)与[坐标页](development/2026-12-20-beziercells.md)共用一次提交。[坐标复制](development/2026-12-20-point-clipboard.md)和[形态键输入](development/2026-12-20-blendinputs.md)已接入，实窗验证留后。

## 2026-12-20 · R538–R541 · 通道盒选点坐标支持多格录入（开发中）

- [通道盒坐标格](development/2026-12-20-channel-cells.md)接入[原生拖选](development/2026-12-20-pointgesture.md)及网格与控制点的批量更新。后续以局部坐标、不误改隐藏点和一次撤销为验收边界。

## 2026-12-20 · R531–R537 · 视区和专业菜单可把常用操作放到工具架（开发中）

- [从视区加入工具架](development/2026-12-20-panel-to-shelf.md)串起[视区正文](development/2026-12-20-panerows.md)、[鼠标手势](development/2026-12-20-panecapture.md)与[专业菜单](development/2026-12-20-workflowshelf.md)。功能开发阶段，未编译或验收。

## 2026-12-20 · R527–R530 · 热盒标题与对应菜单共用中键重复记录（开发中）

- [Space 标题中键](development/2026-12-20-hotbox-title-mmb.md)已接主栏、视区栏与原生热盒。跨入口行为及回归随功能完成后统一验证。

## 2026-12-20 · R523–R526 · 个人标记菜单链接子环，从工具架选取动作（开发中）

- [分支规则](development/2026-12-20-marking-branches.md)贯通[编辑器](development/2026-12-20-ringlinkui.md)、[原生子环](development/2026-12-20-ringbranches.md)和[工具架入口](development/2026-12-20-shelftoring.md)。

## 2026-12-20 · R518–R522 · 热盒轻按开关、个人方向短标题和实时指示（开发中）

- [轻按行为](development/2026-12-20-hotbox-tap-action.md)独立于[个人菜单标题](development/2026-12-20-marking-labels.md)。[编辑](development/2026-12-20-slotcaption.md)与[只读状态](development/2026-12-20-slotstate.md)共享原始动作目录。

## 2026-12-20 · R512–R517 · 属性编辑器的所选、焦点、属性与显示菜单（开发中）

- [属性菜单行](development/2026-12-20-attribute-menu-line.md)串联[焦点](development/2026-12-20-attribute-focus.md)、[所选](development/2026-12-20-attrobjects.md)、[显示](development/2026-12-20-attrfilter.md)和[额外属性](development/2026-12-20-attrextra.md)。[字段保护](development/2026-12-20-extraguard.md)限于新入口。

## 2026-12-20 · R509–R511 · 组件环拾取细分笼点，工具包跟随编辑键图（开发中）

- [细分笼入口](development/2026-12-20-mask-cage.md)使用[已有预览](development/2026-12-20-cagepoints.md)和[生效键图](development/2026-12-20-meshkeytips.md)。

## 2026-12-20 · R505–R508 · 多网格方向键与独显中的定向双击（开发中）

- [起点归属](development/2026-12-20-spanowner.md)接入[受限路径](development/2026-12-20-spanmask.md)。方向键用[多网格移动](development/2026-12-20-walkgroup.md)和[原生投影](development/2026-12-20-walkbatch.md)共享可见性。

## 2026-12-20 · R500–R504 · 属性编辑器内固定目标、对象约束和形状数据（开发中）

- [侧栏图钉](development/2026-12-20-attribute-inline-pin.md)及[输入边界](development/2026-12-20-pinfocus.md)与[对象](development/2026-12-20-attribute-object.md)、[约束](development/2026-12-20-attrconstraints.md)和[数据](development/2026-12-20-attrshape.md)共用原生属性。

## 2026-12-20 · R495–R499 · 属性编辑器按输入切页和材质表面控件（开发中）

- [属性页签](development/2026-12-20-attribute-input-tabs.md) 接入[滚轮](development/2026-12-20-tabwheel.md)、[长链查找](development/2026-12-20-attribute-find.md)、[修改器](development/2026-12-20-modfields.md)及[材质](development/2026-12-20-shaderfields.md)。

## 2026-12-20 · R490–R494 · 通道盒按点读写局部坐标与右侧面板中键平移（开发中）

- [通道盒局部坐标](development/2026-12-20-channel-point-panel.md) 复用[顶点](development/2026-12-20-vertexchannels.md)与[控制点](development/2026-12-20-pointchannels.md)。[上下双区](development/2026-12-20-stackpan.md)与[大纲快速平移](development/2026-12-20-fast-tree-pan.md)使用同一加速倍率。

## 2026-12-20 · R486–R489 · 大纲中键编排对象和多集合 Shift 复制（开发中）

- [大纲中键](development/2026-12-20-outliner-mmb.md) 复用[父级](development/2026-12-20-treeparent.md)及[自定义排序](development/2026-12-20-treesort.md)。[多集合复制](development/2026-12-20-shiftmembers.md) 仅在同一场景。

## 2026-12-20 · R480–R485 · Shift 拖动手柄复制多物体、挤出面组与边界链（开发中）

- [Shift 手柄](development/2026-12-20-shift-transform.md) 串起[多选复制](development/2026-12-20-shiftmulti.md)、[面组](development/2026-12-20-shiftregions.md)、[边界链](development/2026-12-20-shiftedgeborder.md)。[全局软选择](development/2026-12-20-softbatches.md) 限制临时记录量。

## 2026-12-20 · R476–R479 · 软选择的中键调径、曲线和色带（开发中）

- [半径与衰减编辑](development/2026-12-20-softprofile-controls.md) 已接入，设置限当前视区，跨编辑器和撤销待后置验收。

## 2026-12-20 · R470–R475 · 跨网格软选择和协作索引（开发中）

- [全局衰减](development/2026-12-20-soft-global.md) 已写独立预览与写回，仅在可用全局撤销、直接工具拖动和满足条件的外部网格启用。未验证前不承诺可用于生产。

## 2026-12-20 · R457–R469 · 建模工具包的选择与视窗拖选（开发中）

- [选择控制](development/2026-12-20-toolkitselect.md) 与 [拖选](development/2026-12-20-dragselect.md) 已接入，验证排入功能完成后的清单。

## 2026-12-20 · R444–R456 · 目标焊接、折痕划动和四边形边角（开发中）

- [多选焊接](development/2026-12-20-weldpaths.md)、[折痕手势](development/2026-12-20-creasegesture.md)、[边界补角](development/2026-12-20-quadcorner.md) 保留原生入口。网格边界、UV 及手势合并列入后续分项验证。

## 2026-12-20 · R433–R443 · 视图内编辑器与面挤出分段（开发中）

- [视图内编辑器](development/2026-12-20-inview.md) 与 [重做归属](development/2026-12-20-inviewowners.md) 共用上一步操作。[多段挤出](development/2026-12-20-extrudesteps.md) 选区、数据层和 undo 待分项验证。

## 2026-12-20 · R428–R432 · 参考面投射与完成连接（开发中）

- [活动约束](development/2026-12-20-quadliveoptions.md)和[完成连接](development/2026-12-20-connectcomplete.md)已接入，后续优先处理建模操作后的视图内编辑。

## 2026-12-20 · R423–R427 · 交互连接工具（开发中）

- [连接工具](development/2026-12-20-connect-gesture.md)的[面带](development/2026-12-20-connectstrip.md)、[虚线预览](development/2026-12-20-connectdashes.md)与[中键调参](development/2026-12-20-connectdrag.md)共用原注册入口。

## 2026-12-20 · R412–R422 · 边界附加与创建多边形（开发中）

- [边界附加](development/2026-12-20-append-polygon.md)、[创建多边形](development/2026-12-20-polyfacetdiv.md) 和[最近工具](development/2026-12-20-recentdraw.md)已接入。继续推进建模工具的预览、参数拖动和工具交接。

## 2026-12-20 · R393–R411 · 四边形绘制与活动参考曲面（开发中）

- [四边形绘制](development/2026-12-20-quaddraw.md) 与[手势](development/2026-12-20-quadgestures.md)已接入，继续按 Maya 区分边界附加和原生 Poly Build。

## 2026-12-20 · R388–R392 · 关系编辑器的四个原生入口（开发中）

- [关系编辑器](development/2026-12-20-linkmenus.md)沿用 Maya 菜单位置，复用 Blender 现有数据和面板。

## 2026-12-20 · R384–R387 · 分离粒子标记和粒子实例显示（开发中）

- [粒子分类显示](development/2026-12-20-particle-display.md)补齐两个独立过滤项。

## 2026-12-20 · R380–R383 · 独立的拍屏叠加显示与帧号（开发中）

- [拍屏显示与确认](development/2026-12-20-blast-review.md)接通源视口覆盖、叠加层和逐帧 HUD，保留原生图像戳。

## 2026-12-20 · R373–R379 · 当前视区的网格包围盒（开发中）

- [视区包围盒](development/2026-12-20-viewport-box.md) 汇合 [显示与拾取](development/2026-12-20-viewboundsdraw.md)、[吸附](development/2026-12-20-viewboundssnap.md) 及 [菜单切换](development/2026-12-20-bounds-menu.md)。

## 2026-12-20 · R368–R372 · 实体视区补双面照明与硬件雾（开发中）

- [着色与照明](development/2026-12-20-fog-lighting.md) 将 [双面照明](development/2026-12-20-backlight.md) 和 [深度雾](development/2026-12-20-workfog.md) 限于 [会话预览](development/2026-12-20-shading-session.md)，保留 [独立选项](development/2026-12-20-fogoptions.md)。

## 2026-12-20 · R367 · 视区和时间轴分别设置切镜快捷键（开发中）

- [视区切镜键](development/2026-12-20-cutviewkeys.md) 沿用时间轴的操作器和原生键图，不增加启动时监听。

## 2026-12-20 · R364–R366 · 跟随视区可按时间轴标记切镜（开发中）

- [切镜子菜单](development/2026-12-20-shot-menu.md) 与 [时间轴查找](development/2026-12-20-cutview.md) 共用操作器，搭配 [HUD 当前区段](development/2026-12-20-cuthud.md)。

## 2026-12-20 · R362–R363 · 视区可独立跟随场景摄影机（开发中）

- [视图菜单与序列摄影机](development/2026-12-20-sequence-panel.md) 通过 [视区返回位置](development/2026-12-20-sequenceview.md) 恢复原视角，区分按面板跟随与实际跳帧。

## 2026-12-20 · R358–R361 · 在相机视图显示真实滚转轴心（开发中）

- [胶片轴心](development/2026-12-20-film-pivot.md) 的[当前视区标记](development/2026-12-20-rollpivot.md)、[菜单命令](development/2026-12-20-rollaction.md)和[滚转中心绘制](development/2026-12-20-rollguide.md)已接入。

## 2026-12-20 · R353–R357 · 滑动边中键临时越界与独立工具菜单（开发中）

- [滑动边](development/2026-12-20-edgeslide.md) 的[操作提示](development/2026-12-20-slideinput.md)、[当前工具菜单](development/2026-12-20-slidemark.md)和[输入来源](development/2026-12-20-slide-source.md)已接入。[R251–352 接手索引](development/2026-12-20-interaction-index.md)按操作跳转。

## 2026-12-20 · R348–R352 · 偏移循环边沿中心边双侧定位（开发中）

- [双侧偏移](development/2026-12-20-offset-drag.md) 的[中心边](development/2026-12-20-ringoffset.md)、[拖动](development/2026-12-20-ringdistance.md)、[工具设置](development/2026-12-20-ringoffsetui.md)和[标记菜单](development/2026-12-20-offsetmark.md)已接入源码。

## 2026-12-20 · R341–R347 · 插入循环边可分段选取和转向（开发中）

- [待确认插环](development/2026-12-20-loop-auto.md) 覆盖[虚线](development/2026-12-20-ringstroke.md)、[平滑角](development/2026-12-20-ringsmooth.md)、[设置](development/2026-12-20-ringoptions.md)、[路径](development/2026-12-20-ringpartial.md)、[右键完成](development/2026-12-20-ringcomplete.md)和[工具包](development/2026-12-20-ringkit.md)。

## 2026-12-20 · R334–R340 · 插入循环边按下定位，拖动预览，松开插入（开发中）

- [插入循环边](development/2026-12-20-loop-placement.md) 的[定位](development/2026-12-20-ringpath.md)、[悬停](development/2026-12-20-ringhover.md)、[工具设置](development/2026-12-20-ringtool.md)、[边流](development/2026-12-20-ringflow.md)、[当前工具菜单](development/2026-12-20-ringmark.md)与[键图](development/2026-12-20-ringinput.md)已接入源码。

## 2026-12-20 · R330–R333 · 恢复区域图和移轴光轴参考（开发中）

- [相机菜单](development/2026-12-20-camera-gate-guides.md)贯通[作用域](development/2026-12-20-guideactions.md)、[视区标记](development/2026-12-20-guideflags.md)和[相机框绘制](development/2026-12-20-filmchart.md)。

## 2026-12-20 · R325–R329 · 通道盒组合筛选与多格录入（开发中）

- [显示筛选](development/2026-12-20-channeltypes.md)、[个人条目](development/2026-12-20-channelpresets.md)和[值框选择](development/2026-12-20-channel-value-field.md)共用固定上下区。[点击](development/2026-12-20-valuepick.md)与[数值提交](development/2026-12-20-valueapply.md)分开。

## 2026-12-20 · R323–R324 · 视图标题重复与中键拖动分开（开发中）

- [视图菜单](development/2026-12-20-viewrepeat.md)共用既有可用性检查。[标题拖动](development/2026-12-20-menupan.md)越过阈值后交回原生平移。

## 2026-12-20 · R318–R322 · 从空格热盒分离菜单（开发中）

- [目录对应](development/2026-12-20-hotboxtarget.md)、[快照](development/2026-12-20-tearsnapshot.md)、[列顶留白](development/2026-12-20-tearline.md)与[绘制](development/2026-12-20-teardraw.md)供[热盒分离](development/2026-12-20-tear-click.md)使用。

## 2026-12-20 · R315–R317 · 主菜单和视图标题中键重复（开发中）

- [标题中键](development/2026-12-20-menumiddle.md)／[视图区复用](development/2026-12-20-panelrepeat.md)／[按菜单记忆](development/2026-12-20-menu-repeat.md) 共用现有 Blender 后端。

## 2026-12-20 · R314 · 分离菜单支持添加到主工具架（开发中）

- [独立窗口添加到工具架](development/2026-12-20-palette-shelf.md)复用现有工具架写入和撤回。

## 2026-12-20 · R309、R311–R313 · 顶部菜单可以分离成独立的小窗（开发中）

- [菜单分离](development/2026-12-20-menu-palette.md)使用[临时窗口](development/2026-12-20-menufloat.md)和[顶部虚线](development/2026-12-20-menugrip.md)，动态提供者保留[原生弹出入口](development/2026-12-20-palettehost.md)。

## 2026-12-20 · R307–R308、R310 · 雕刻笔刷按住调整与快捷键设置（开发中）

- [雕刻键图](development/2026-12-20-sculpt-keys.md)共用[按住调节](development/2026-12-20-brushhold.md)和[切换画笔](development/2026-12-20-sculptswitch.md)的输入归属。

## 2026-12-20 · R303–R306 · 方向环编辑关键帧，多网格编辑保留活动走选（开发中）

- [关键帧方向环](development/2026-12-20-key-marking.md)复用原生弹层，分接[切线与标记](development/2026-12-20-keytangent.md)和[增减时间与剪贴](development/2026-12-20-keymarkedit.md)。[多网格走选](development/2026-12-20-walkmulti.md)只修改活动网格的选择。

## 2026-12-20 · R299–R302 · 曲线上按指针时间插键，动画编辑器中拖浏览（开发中）

- [插键](development/2026-12-20-graphinsert.md)与[时间提示](development/2026-12-20-graph-gesture.md)、[图表虚拟时间](development/2026-12-20-editorscrub.md)共用[输入优先级](development/2026-12-20-editor-input.md)。

## 2026-12-20 · R298 · Alt＋3 位移修改器预览（开发中）

- [位移预览](development/2026-12-20-displacement.md)作为物体模式快捷键，保留原生修改器数据和个人改键。

## 2026-12-20 · R293–R297 · 沿网格、曲线、曲面和晶格移动选择（开发中）

- [方向键入口](development/2026-12-20-component-walk.md)覆盖[面环](development/2026-12-20-facewalk.md)、[顶点](development/2026-12-20-vertwalk.md)、[控制网](development/2026-12-20-controlwalk.md)和[原生活动点](development/2026-12-20-controlactive.md)。

## 2026-12-20 · R289–R292 · 节点编辑器选择与显示，渲染结果按键（开发中）

- [编辑器按键](development/2026-12-20-node-editor-keys.md)接入[节点属性](development/2026-12-20-nodeattrs.md)、[上下游选择](development/2026-12-20-nodeflow.md)与[渲染槽](development/2026-12-20-renderviewkeys.md)，沿用原有节点树和图像数据。

## 2026-12-20 · R284–R288 · 个人标记菜单直接改键与常用方向动作（开发中）

- [按住方向环](development/2026-12-20-personalnative.md)、[独立绑定](development/2026-12-20-personal-shortcut.md)、[编辑器提示](development/2026-12-20-personalbinding.md)、[方向动作](development/2026-12-20-personalactions.md)和[键位定位](development/2026-12-20-personal-key-navigation.md)共用四个原槽位和原生方向环。

## 2026-12-20 · R280–R283 · 多网格平滑预览与层列表拖动（开发中）

- [显示层眼睛](development/2026-12-20-layereyes.md)只约束通道盒下区。
- [多选预览](development/2026-12-20-multi-smooth.md)、[物体线笼](development/2026-12-20-objectcage.md)与[多选级别](development/2026-12-20-multi-level.md)沿用原有细分预算、会话登记与显示开关。

## 2026-12-20 · R277–R279 · 平滑代理、批量溶解和快捷键反查（开发中）

- [代理按键](development/2026-12-20-proxykeys.md)与[实键反查](development/2026-12-20-keylisten.md)保留原键图和个人设置。
- [多选删除边或顶点](development/2026-12-20-multidissolve.md)复用 Blender 原生溶解。

## 2026-12-20 · R270–R276 · 视区工具键、画框导航和选面指定材质（开发中）

- [建模按键](development/2026-12-20-meshentry.md)、[预览级别](development/2026-12-20-previewstep.md)、[图像平面](development/2026-12-20-panelshort.md)和[画框](development/2026-12-20-camera-hotkey.md)均沿用已有工具或属性。[Shift+J](development/2026-12-20-relativesnap.md)保留现状。
- [指定新材质](development/2026-12-20-materialkey.md)和[选择面](development/2026-12-20-facematerial.md)按编辑模式明确作用范围。

## 2026-12-20 · R265–R269 · 通道盒名称显示、参考面放置和数值输入（开发中）

- [通道名称](development/2026-12-20-channelnames.md)、[分隔条](development/2026-12-20-resetdivider.md)与[欧拉顺序](development/2026-12-20-numeric-euler.md)保留原生属性。
- [参考表面](development/2026-12-20-liveplace.md)、[重复圆环](development/2026-12-20-repeat-ring.md)复用原生投射和创建器。

## 2026-12-20 · R261–R264 · 浮窗页签回停、通道盒插入选项和各自原点（开发中）

- [页签回停](development/2026-12-20-retab.md)和[关键帧数值](development/2026-12-20-pasteconnect.md)复用原入口。
- [边面分岛](development/2026-12-20-islandpivot.md)与[切镜来源](development/2026-12-20-cut-navigation-source.md)沿用原生工具和场景同步。

## 2026-12-20 · R257–R260 · 数值变换的共同轴心、切镜键和停靠反馈（开发中）

- [活动组件](development/2026-12-20-activepivot.md)、[共同轴心](development/2026-12-20-shared-pivot.md)、[切镜键](development/2026-12-20-cutkeys.md)和[停靠提示](development/2026-12-20-tabhint.md)按各自工作流待验。

## 2026-12-20 · R254–R256 · 在指针处重复创建、原侧栏与切换选键（开发中）

- [指针处重复创建](development/2026-12-20-repeat-pointer.md)、[原侧栏身份](development/2026-12-20-sidebarorigin.md)和[相邻选键](development/2026-12-20-stepselected.md)待逐项验证。

## 2026-12-20 · R251–R253 · 镜头导航、浮窗放回和曲线撤点（开发中）

- [切镜导航](development/2026-12-20-cutslider.md)、[单页放回](development/2026-12-20-panelreturn.md)与[曲线撤点](development/2026-12-20-curvereturn.md)已接入开发分支，待集中验证。

## 2026-12-20 · R250 · 开发接手与阶段顺序

- 从[操作与实现索引](development/2026-12-20-interaction-map.md)查找用户操作与入口，功能开发阶段仅记待验范围。

## 2026-12-20 · R248–R249 · 创建多边形角点与长菜单防误触（开发中）

- [点选轮廓角点](development/2026-12-20-polygonhandle.md)和[子菜单重排保护](development/2026-12-20-hotboxenabled.md)待实窗验收。

## 2026-12-20 · R245–R247 · 通道盒的整段关键帧（开发中）

- [通道关键帧](development/2026-12-20-channel-key-editor.md)复用[控制点记录](development/2026-12-20-keyrecords.md)和[插入规则](development/2026-12-20-keyinsert.md)，核对各入口及多目标事务的待验场景。

## 2026-12-20 · R242–R244 · 轮廓角点微调和从热盒添加工具（开发中）

- [角点微调](development/2026-12-20-polygonadjust.md)、[从热盒添加到工具架](development/2026-12-20-shelfhotbox.md)和[解除镜头绑定](development/2026-12-20-cameralinks.md)保留旧手势和数据操作边界。

## 2026-12-20 · R238–R241 · 多边形退点、工具架和摄影机关系（开发中）

- [退回落点](development/2026-12-20-polygonundo.md)、[工具架来源](development/2026-12-20-toolboxdrag.md)、[摄影机标记](development/2026-12-20-cameraeditor.md)和[紧凑搜索](development/2026-12-20-command-compact.md)待分项验证。

## 2026-12-20 · R237 · 底部命令搜索历史（开发中）

- [底部搜索历史](development/2026-12-20-command-history.md) 为当前搜索框提供最近文字和草稿恢复，待集中验证。

## 2026-12-20 · R233–R236 · 节点添加、测量值、层级选择及找回工具设置（开发中）

- [创建节点](development/2026-12-20-create-node-panel.md)、[网格测量](development/2026-12-20-measureoverlay.md)、[方向键与视区过滤](development/2026-12-20-shortcutlayers.md)和[定位工具设置](development/2026-12-20-toolsettingsfocus.md)进入源码。

## 2026-12-20 · R229–R232 · 面板工具、工具架快捷键和分离设置页（开发中）

- [面板共用物体工具](development/2026-12-20-panel-object-dialogs.md)、[骨架姿态库](development/2026-12-20-panelpose.md)、[查找已有快捷键](development/2026-12-20-shelfkeypick.md)和[分离工具设置](development/2026-12-20-movetoolcross.md)已接入。

## 2026-12-20 · R225–R228 · 退空后插环、通道路径与层成员（开发中）

- [多切割退空插环](development/2026-12-20-cut-restart-loop.md)、[时间轴适配显示](development/2026-12-20-timemarkmenu.md)、[复制通道路径](development/2026-12-20-dockclipboard.md)、[层成员](development/2026-12-20-layercontext.md)进入本地源码。

## 2026-12-20 · R221–R224 · 重起多切割、工具提示及拍屏图片（开发中）

- [退空后重新吸附](development/2026-12-20-cutinteraction.md)、[恢复拖切与两击](development/2026-12-20-cut-restart-slice.md)、[工具提示](development/2026-12-20-mainhelp.md)及[拍屏图像空物体](development/2026-12-20-imagefilter.md)进入本地源码。

## 2026-12-20 · R217–R220 · 本地教程、网格缓存显示和立体摄影机组（开发中）

- [本地交互教程](development/2026-12-20-helpstart.md)、[缓存显示](development/2026-12-20-cacheview.md)、[近中远摄影机组](development/2026-12-20-stereogroup.md)和[立体菜单](development/2026-12-20-stereo-menu.md)已在本地接入。

## 2026-12-20 · R213–R216 · 工作区、抬头显示、绘制属性和灯光（开发中）

- [工作区](development/2026-12-20-workspacevariants.md)、[骨架及毛发显示](development/2026-12-20-hudrig.md)、[绘制目标](development/2026-12-20-modelingpaint.md)和[灯光](development/2026-12-20-environment-volume-lights.md)进入源码。保留原编辑器、绘制入口及普通灯光。

## 2026-12-20 · R209–R212 · 固定属性页、跨架复制和热盒级联（开发中）

- [固定属性页](development/2026-12-20-attrpin.md)、[跨页复制按钮](development/2026-12-20-shelfworkflow.md)、[恢复目标焊接](development/2026-12-20-modellingtoggle.md)和[热盒子菜单避让](development/2026-12-20-hotbox-cascade-space.md)已进入本地源码，待逐项验证。

## 2026-12-20 · R205–R208 · 按物体分类显示、保存视口预设和独立拍屏过滤（开发中）

- [视口物体分类](development/2026-12-20-role-visibility.md)同时接[菜单](development/2026-12-20-rolemenus.md)、[拍屏](development/2026-12-20-roleplayblast.md)和[个人预设](development/2026-12-20-rolepresets.md)。保留原生类型和独立视区，未开始验收。

## 2026-12-20 · R201–R204 · 材质加载读数、纹理控制显隐、文字排版和运动路径（开发中）

- [材质加载](development/2026-12-20-material-hud.md)、[纹理控制物体](development/2026-12-20-displayroles.md)、[文字排版](development/2026-12-20-typetool.md)、[运动路径](development/2026-12-20-windoweditors.md)已接到原有行，待后续集中验收。

## 2026-12-20 · R197–R200 · 组件数值输入、按轴选通道和仅看已改快捷键（开发中）

- [组件数值输入](development/2026-12-20-component-input.md)、[按轴选通道](development/2026-12-20-channelmenu.md)、[仅改键](development/2026-12-20-keysets.md)、[工具包参数](development/2026-12-20-toolkitflow.md)合入源码，验证后置。

## 2026-12-20 · R193–R196 · 大纲分支、快速划入子菜单与多物体数值变换（开发中）

- [大纲分支](development/2026-12-20-outlinerflow.md)、[热盒快速划入](development/2026-12-20-hotboxflow.md)、[隐藏手柄输入](development/2026-12-20-toolflow.md)、[多物体数值变换](development/2026-12-20-quick-hierarchy.md)已落入源码，留待集中验证。

## 2026-12-20 · R192 · 插入循环边时跟随曲率（开发中）

- [插环边流](development/2026-12-20-cut-loop-flow.md) 已接入三种 Ctrl 插环和预览；独立编辑边流仍然可用。

## 2026-12-20 · R189–R191 · 长列表滚动、快捷键冲突定位和空选剖分（开发中）

- [双区列表](development/2026-12-20-panelaccess.md)、[热键冲突定位](development/2026-12-20-hotkeylocate.md) 与 [剖分回退](development/2026-12-20-toolselection.md) 接到当前作用域的原生控件。

## 2026-12-20 · R188 · 三平面剖分后提取面（开发中）

- [三平面提取](development/2026-12-20-axis-slice-extract.md) 复用同一切片侧别处理与原生重做。

## 2026-12-20 · R184–R187 · 切片单侧结果与笼预览（开发中）

- [切片结果](development/2026-12-20-knife-slice-output.md) 串接 [几何侧别](development/2026-12-20-sliceside.md)、[切片热盒](development/2026-12-20-slicering.md) 与工具设置。[笼预览](development/2026-12-20-knifecage.md) 复用现有显示操作。

## 2026-12-20 · R182 · 多切割首刀从面上拖出切片（开发中）

- [Shift 拖切](development/2026-12-20-shiftcuts.md) 只在多切割待命时解释 Shift 拖动，复用当前编辑笼和切片预览。

## 2026-12-20 · R181、R183 · 编辑边流和显示层行选择（开发中）

- [编辑边流](development/2026-12-20-edgeflow.md) 和 [显示层行选择](development/2026-12-20-layerquick.md) 复用现有入口和数据。

## 2026-12-20 · R180 · 多切割新边细分（开发中）

- [多切割新边细分](development/2026-12-20-cut-edge-divisions.md) 把吸附位置与新边分段独立配置。

## 2026-12-20 · R177–R179 · 建模工具包内调参和多切割反馈（开发中）

- [内嵌设置](development/2026-12-20-toolkitoptions.md)、[新边软硬](development/2026-12-20-cutsoftness.md) 和 [落点颜色](development/2026-12-20-cutcolors.md) 共用现有工具属性和 Knife 缓存。

## 2026-12-20 · R176 · 多切割的 YZ、ZX、XY 剖分（开发中）

- [沿固定平面剖分](development/2026-12-20-slice-planes.md) 接入 Blender 原生剖分与操纵器，避免对局部选择执行整侧删除。

## 2026-12-20 · R173–R175 · 热盒中心键、工具架恢复和非网格物体单轴拖动（开发中）

- [热盒个人菜单](development/2026-12-20-boxmotion.md)、[工具架恢复](development/2026-12-20-shelfmanage.md)、[物体单轴续拖](development/2026-12-20-axisinteraction.md) 已完成本地实现。

## 2026-12-20 · R172 · 多切割通过两次单击定义切片（开发中）

- [多切割两点切片](development/2026-12-20-knife-click-slice.md) 复用原生刀具的点击、交点与可调切片，无新增几何库。

## 2026-12-20 · R169–R171 · 焊接目标提示、右栏切换和标记菜单单项复制（开发中）

- [目标焊接](development/2026-12-20-weld-target.md)、[属性页切换](development/2026-12-20-righttabs.md) 和 [标记菜单单项复制](development/2026-12-20-markitems.md) 按已有工具、当前页和本次弹窗作用域接入。

## 2026-12-20 · R168 · 视窗按钮按组收放（开发中）

- [视窗按钮分组](development/2026-12-20-panel-icon-bar.md) 接入七组 31 个按钮槽和工作区配置，保持上方六个菜单与右栏上下两区。

## 2026-12-20 · R165–R167 · 标记菜单分配历史、时间码与碰撞网格（开发中）

- [碰撞网格](development/2026-12-20-colliders.md)、[标记菜单分配历史](development/2026-12-20-markeditor.md)、[时间标尺](development/2026-12-20-lowerbar.md)待验。

## 2026-12-20 · R164 · 图像与网格转换入口（开发中）

- [转换与导入交互范围](development/2026-12-20-texture-to-geometry.md) 约束正文及选项的非交互调用。

## 2026-12-20 · R162–R163 · 液体转网格和渲染组右键（开发中）

- [液体网格转换](development/2026-12-20-liquidmesh.md)与[顶部渲染组](development/2026-12-20-statusinput.md)待验证。

## 2026-12-20 · R160–R161 · 视窗临时色彩预览（开发中）

- [视窗颜色预览](development/2026-12-20-viewport-color-preview.md)和[分级横拖](development/2026-12-20-displaydrag.md)接入现有 Blender 显示管线。预览范围、Raw、浮动与输出隔离待验。

## 2026-12-20 · R157–R159 · 短分区滚动、环切和热盒子环（开发中）

- [双区滚动](development/2026-12-20-dockheight.md)、[持续环切参数](development/2026-12-20-meshtool.md)和[外区重复起划](development/2026-12-20-radialzone.md)待上机。

## 2026-12-20 · R156 · Illustrator 8 曲线与倒角（开发中）

- [Illustrator 路径](development/2026-12-20-illustrator-paths.md) 接入现有菜单主行与选项，记录上游许可、支持范围及文件读取边界。

## 2026-12-20 · R153–R155 · 编辑叠加层、工具架撤回与连续连接（开发中）

- [编辑叠加层](development/2026-12-20-viewops.md)、[工具架撤回](development/2026-12-20-shelfops.md)和[持续连接](development/2026-12-20-meshops.md)待交互验收。

## 2026-12-20 · R152 · 纹理平面分色（开发中）

- [平面分色输出](development/2026-12-20-texture-colors.md) 对图标、标牌和像素画增加边界与颜色输出，保留原图和材质。

## 2026-12-20 · R149–R151 · 滑动边、层区间和工具选项（开发中）

- [滑动边设置](development/2026-12-20-weldops.md)、[显示层追加区间](development/2026-12-20-layer-extend-range.md)和[变换工具选项快捷键](development/2026-12-20-toolops.md)进入待验清单。

## 2026-12-20 · R148 · 纹理到几何体（开发中）

- [纹理到几何体](development/2026-12-20-texture-to-geometry.md) 复用构建内置 Potrace 与填充算法，主行与选项共用输入处理和投影。等待集中验收。

## 2026-12-20 · R147 · 多切割的 Maya 修饰键与边刻度（开发中）

- [多切割修饰键](development/2026-12-20-knife-modifiers.md) 增加可切换的落点交互、边等分标记和面内直角引导。

## 2026-12-20 · R144–R146 · 最近命令重用、个人布局和定向选段（开发中）

- [最近命令选项](development/2026-12-20-repeatops.md)、[个人布局过期保护](development/2026-12-20-layoutops.md)、[选择约束与选段](development/2026-12-20-pickops.md)沿用原编辑器和用户键位。

## 2026-12-20 · R143 · 多切割当前工具标记菜单（开发中）

- [多切割标记菜单](development/2026-12-20-knife-menu.md) 将已有当前工具菜单扩展至多切割，沿用原生工作区工具属性。

## 2026-12-20 · R141–R142 · 建模菜单选区保护与切片临时吸附（开发中）

- [建模划选的来源保护](development/2026-12-20-modelring.md)和[切片端点吸附](development/2026-12-20-knife-slice-input.md)保持交互指向按下时的目标。

## 2026-12-20 · R139–R140 · 组件工具选项与通道区间选择（开发中）

- [组件工具选项](development/2026-12-20-polyops.md)和[通道区间](development/2026-12-20-channelops.md)沿用已有参数对话框与通道选择。

## 2026-12-20 · R138 · 多切割的快切与可调切片（开发中）

- [切片手势](development/2026-12-20-knife-slice-input.md) 增加快速切片、可调切片和独立可见面选项。

## 2026-12-20 · R135–R137 · 右侧分隔、工具包设置和投影切换（开发中）

- [工具包](development/2026-12-20-toolkit-input.md)、[分隔拖动](development/2026-12-20-sidebar-input.md)、[视图投影](development/2026-12-20-views-input.md) 统一已有工具和编辑器上下文。

## 2026-12-20 · R132–R134 · 伴随菜单、工具架状态和关联键位（开发中）

- [W/E/R 斜划](development/2026-12-20-marking-input.md)、[工具架放置反馈](development/2026-12-20-shelf-ui.md)、[按命令和按键反查](development/2026-12-20-hotkey-ui.md) 接入现有菜单和原生键图。

## 2026-12-20 · R131 · 多切割起刀前插环（开发中）

- [多切割起刀前插环](development/2026-12-20-knife-loop-input.md) 复用边拾取、刀具预览和切面，连续插环无需切走工具。

## 2026-12-20 · R130 · 多切割退回末点（开发中）

- [多切割逐点退回](development/2026-12-20-cut-step-back.md)复用刀具自身的撤销栈。

## 2026-12-20 · R129 · 多切割调整已落切点（开发中）

- [多切割调点](development/2026-12-20-cut-point-drag.md)区分用户点和自动交点，保留变换交接和复制语义。

## 2026-12-20 · R128 · 回车跳过剩余创建步骤（开发中）

- [跳过创建步骤](development/2026-12-20-placement-finish.md)统一单击默认值、回车与新工具接替。

## 2026-12-20 · R125–R127 · 标记菜单松手、骨骼反选和轨道选择（开发中）

- [方向列表](development/2026-12-20-ring-input.md)、[条件反选键](development/2026-12-20-modeling-keys.md)与[动画轨道选择](development/2026-12-20-layer-input.md)补齐现有入口。

## 2026-12-20 · R124 · 后续拖动的精细与快速调整（开发中）

- [创建拖动速度](development/2026-12-20-placement-precision.md)按阶段复用原有视窗投影。

## 2026-12-20 · R120–R123 · 七种多边形的交互创建（开发中）

- [多边形交互放置](development/2026-12-20-polygon-placement.md)覆盖七种补充形状，复用原生创建与已接入的网格构建。

## 2026-12-20 · R119 · 着色时显示线框的按钮与菜单同步（开发中）

- [视窗菜单和按钮](development/2026-12-20-view-menu.md)统一线框叠加的状态。

## 2026-12-20 · R118 · 悬停切换显示时保留空选择（开发中）

- [预选与显示](development/2026-12-20-pick-menu.md)按命令需要决定是否接纳悬停元素。

## 2026-12-20 · R117 · 通道盒直接找锁定行（开发中）

- [锁定行筛选](development/2026-12-20-channel-rows.md)与现有未锁定行共用锁定规则。

## 2026-12-20 · R116 · 连续创建时直接换形状（开发中）

- [创建时换形状](development/2026-12-20-placement-handoff.md)复用工具交接与视窗来源，保留已完成的独立物体。

## 2026-12-20 · R115 · 新建方体和平面的中心手势（开发中）

- [中心拖动和等比](development/2026-12-20-placement-modifiers.md)把状态栏提示、放置光标与实际事件对应。

## 2026-12-20 · R114 · Shift 单击直接减选（开发中）

- [Shift 多选切换](development/2026-12-20-pick-flow.md)只给默认点击项加标记，使用原有命中、选择通知与撤销。

## 2026-12-20 · R113 · 空选时通道显示设置可用（开发中）

- [通道盒空选菜单](development/2026-12-20-channel-empty.md)区分本视图显示设置和对象操作，保留双区。

## 2026-12-20 · R112 · 摄影机参考框可随时关闭（开发中）

- [摄影机预览退出](development/2026-12-20-camera-view.md)与热盒复用现有操作和关闭路径。

## 2026-12-20 · R111 · 接手入口

- [交互开发接手指南](development/2026-12-20-workflow-guide.md)按主页面、工具架、侧栏、输入与建模分工。

## 2026-12-20 · R110 · 创建过程中按住 X、V、C 吸附（开发中）

- [创建时临时吸附](development/2026-12-20-creation-snap.md)独立于场景设置，复用变换已有的目标顺序和曲线命中。

## 2026-12-20 · R109 · 大纲定位多个选中物体（开发中）

- [大纲多选定位](development/2026-12-20-outliner-navigation.md)复用 Blender 大纲的树、祖先展开和定位。

## 2026-12-20 · R108 · 多切割相对角交点刷新（开发中）

- [多切割参考边切换](development/2026-12-20-cut-gesture.md)复用编辑器已有的交点更新。

## 2026-12-20 · R107 · 选择锁状态与左键提示（开发中）

- [选择锁反馈](development/2026-12-20-main-feedback.md)沿用已有帮助行和按钮，不加常驻控件。

## 2026-12-20 · R106 · 点击创建多边形基本体（开发中）

- [点击创建](development/2026-12-20-click-placement.md)复用创建手势与状态提示。切换工具时仍要求有效尺寸。

## 2026-12-20 · R105 · 层编辑器批量显示（开发中）

- [层编辑器批量显示](development/2026-12-20-right-stack.md)复用当前视图层的集合眼睛和原生撤销，保留上下两个常驻区域。

## 2026-12-20 · R104 · 可改绑的摄影机浏览操作（开发中）

- [摄影机浏览快捷键](development/2026-12-20-view-keys.md)复用已有局部视图摄影机逻辑。

## 2026-12-20 · R103 · 工具架沿用交互式创建（开发中）

- [工具架共用创建手势](development/2026-12-20-creation-shelf.md)依据页签、槽和命令身份保留原生路径。

## 2026-12-20 · R102 · 修改菜单与热盒绘制颜色属性（开发中）

- [修改菜单绘制颜色属性](development/2026-12-20-main-menu.md)沿用原生顶点绘制和工具退出流程。

## 2026-12-20 · R101 · 状态行重置物体拾取（开发中）

- [状态行物体拾取默认值](development/2026-12-20-status-row.md)收进已有下拉，避免与“所有物体”的类型切换混用。

## 2026-12-20 · R100 · 按形状决定创建手势（开发中）

- [按形状放置基本体](development/2026-12-20-primitive-gestures.md)将 R98 试制平面参数收进同一组手势，交付前需覆盖取消、连续、撤销及工作区切换。

## 2026-12-20 · R99 · 目标焊接位置（开发中）

- [目标焊接位置](development/2026-12-20-model-settings.md)复用网格编辑器的合并命令，不增加全局快捷键。

## 2026-12-20 · R98 · 平面与平面曲线的一次拖建（开发中）

- [视图放置](development/2026-12-20-planar-creation.md)连接[多边形平面](development/2026-12-20-mesh-plane.md)和[NURBS 平面、方框与圆](development/2026-12-20-nurbs-plane.md)，沿用既有交互开关。

## 2026-12-20 · R97 · 已展开热盒分区的再次点击（开发中）

- [热盒分区点按](development/2026-12-20-zone-flow.md) 区分初次拖动的死区与已展开环上的明确点击。

## 2026-12-20 · R96 · 循环边等距滑移（开发中）

- [循环边设置](development/2026-12-20-edit-flow.md) 复用原生滑移参数，不增加常驻控件。

## 2026-12-20 · R95 · 多切割自定义步长（开发中）

- [多切割自定义步长](development/2026-12-20-knife-interaction.md) 用原生边步长计算支持三等分、六等分等常用位置。

## 2026-12-20 · R94 · 分屏工具交接（开发中）

- [多视图工具交接](development/2026-12-20-multiview-handoff.md) 工具箱与工具架沿用模态处理器的来源，保留单视图工作区切换。

## 2026-12-20 · R93 · 着色模式下的悬停预选（开发中）

- [着色模式与悬停预选](development/2026-12-20-shaded-hover.md) 沿用原生拾取和轮廓，保留穿透选择与渲染视图限制。

## 2026-12-20 · R92 · 工具箱右键设置（开发中）

- [工具箱右键设置](development/2026-12-20-tool-menus.md) 由原工具按钮访问当前设置，保留工具切换和页签恢复逻辑。

## 2026-12-20 · R91 · 视口照明菜单阴影控制（开发中）

- [视口阴影控制](development/2026-12-20-view-options.md) 在已有照明菜单内调整视区阴影及强度。

## 2026-12-20 · R90 · 选择相似物体（开发中）

- [选择相似物体](development/2026-12-20-select-menu.md) 顶部菜单、空格热盒和右键沿用同一命令与选项格。

## 2026-12-20 · R89 · 侧栏页签查找（开发中）

- [侧栏页签查找](development/2026-12-20-sidebar-navigation.md) 从侧栏原生右键访问可见类别，避免窄栏增加固定控件。

## 2026-12-20 · R88 · 通道盒内的插件实例列表（开发中）

- [侧栏插件面板](development/2026-12-20-sidebar-panels.md) 保留双区裁剪，兼容同类别的原生实例列表。

## 2026-12-20 · R87 · 视窗布局历史快捷键（开发中）

- [视窗布局历史按键](development/2026-12-20-key-flow.md) 保留现有默认键位，补齐可自行分配的前进和返回。

## 2026-12-20 · R86 · 按变换组过滤通道（开发中）

- [按组过滤通道](development/2026-12-20-channel-ui.md) 沿用视区的过滤与恢复，不增加面板高度。

## 2026-12-20 · R85 · 切换最近的移动吸附目标（开发中）

- [移动吸附目标历史](development/2026-12-20-live-history.md) 从顶栏恢复先前的单个网格目标，沿用已有适用条件和吸附运算。

## 2026-12-20 · R84 · 工具架成组整理（开发中）

- [工具架成组整理](development/2026-12-20-shelf-organize.md) 延伸原来的指定位置对话框，保持菜单与配置兼容。

## 2026-12-20 · R83 · 显示层空行选择（开发中）

- [空集合行选择](development/2026-12-20-layer-actions.md) 对接当前层列表和多选状态，保留 Blender 集合归属规则。

## 2026-12-20 · R82 · 贝塞尔切线菜单（开发中）

- [贝塞尔切线菜单](development/2026-12-20-bezier-bindings.md) 统一切线和预设映射，保留旧工具架操作。

## 2026-12-20 · R81 · 顶栏移动吸附目标（开发中）

- [顶栏移动吸附目标](development/2026-12-20-live-bar.md) 复用视区独立目标与已有命令，补充只读目标显示。

## 2026-12-20 · R80 · 工具架按钮换绑与跳页（开发中）

- [工具架编辑与跳页](development/2026-12-20-shelf-edit.md) 复用已登记命令、布局配置和撤回操作。

## 2026-12-20 · R79 · 通道盒控制选项（开发中）

- [通道盒控制选项](development/2026-12-20-channel-controls.md) 沿用三个按钮和现有视区设置，补充直选、读数精度与本区恢复。

## 2026-12-20 · R78 · 层名选择与快速编辑（开发中）

- [显示层名称](development/2026-12-20-layer-name.md) 按 Maya 点击顺序处理当前层、区间和属性框，保留原生独显。

## 2026-12-20 · R77 · 仅显示所选层及恢复（开发中）

- [仅显示所选层](development/2026-12-20-layer-isolate.md) 复用视图层批量显隐，保护当前集合和选中物体。

## 2026-12-20 · R76 · 从通道盒冻结变换（开发中）

- [通道名右键冻结变换](development/2026-12-20-channel-freeze.md) 复用原生应用变换和现有确认框。

## 2026-12-20 · R75 · 多层成员选择（开发中）

- [显示层多选成员](development/2026-12-20-layer-members.md) 支持从已选层的右键菜单或层菜单调用。

## 2026-12-20 · R74 · 控制点全选与扩缩（开发中）

- [控制点全选与扩缩](development/2026-12-20-control-selection.md) 延续同一套控制点补充键位和原生回退。

## 2026-12-20 · R73 · 指针下的控制对象直接编辑（开发中）

- [指针下控制对象](development/2026-12-20-control-hover.md) 将 R68 从已选活动对象扩展到悬停命中的控制对象。

## 2026-12-19 · R72 · 控制点 F8 往返与 Alt＋D 清选（开发中）

- [控制点 F8 和 Alt＋D](development/2026-12-19-control-keys.md) 共用组件切换和原生选择操作。

## 2026-12-19 · R71 · 空格热盒的隔离与着色操作（开发中）

- [视口热盒常用项](development/2026-12-19-view-extensions.md) 与主面板共享上一组隔离对象、材质预览和场景世界开关。

## 2026-12-19 · R70 · NURBS 编辑态参数拾取（开发中）

- [编辑态 NURBS 拾取](development/2026-12-19-edit-parameters.md) 复用当前控制笼的参数采样，避免为查看参数而提交编辑。

## 2026-12-19 · R69 · 贝塞尔锚点与手柄划选（开发中）

- [贝塞尔 Shift＋右键](development/2026-12-19-bezier-marking.md) 区分锚点与切线选择，保留原生控制点菜单及手柄类型。

## 2026-12-19 · R68 · 控制对象右键划选（开发中）

- [控制点右键划选](development/2026-12-19-control-marking.md) 将曲线、曲面和晶格接入右键组件切换，保留原生控制点菜单。

## 2026-12-19 · R67 · 蜡笔笔画转 NURBS 管面（开发中）

- [笔画转 NURBS 管面](development/2026-12-19-pencil-nurbs-adapter.md) 共用蜡笔读取器和曲面放样，保留网格与曲线入口。

## 2026-12-19 · R66 · 选定灯光的视区预览（开发中）

- [选定灯光预览](development/2026-12-19-selected-lights.md)采用当前视区的临时状态，沿用 EEVEE 交互入口重置采样，不改着色算法或物体数据。

## 2026-12-19 · R65 · 保护未松手的绘制手势（开发中）

- [持续绘制的工具键](development/2026-12-19-pencil-stroke-release.md)使用现有窗口管理器交接回调。此处沿用操纵器拖动约定，尚无蜡笔专项实机结论。

## 2026-12-19 · R64 · 绘制完成后切换物体工具（开发中）

- [蜡笔会话交接](development/2026-12-19-pencil-return-keys.md)沿用原有绘画会话保护。此步骤仅处理松笔后的切换，活动笔画仍归原生模态工具。

## 2026-12-19 · R63 · 建模热盒的蜡笔工具（开发中）

- [生成菜单](development/2026-12-19-generate.md)采用 Blender 蜡笔动作实义，保护现有图层、材质和共享数据。未调整工作区顶栏或接入外部绘制库。

## 2026-12-19 · R62 · 抬头显示点缓存（开发中）

- [点缓存读数](development/2026-12-19-hud-cache.md)使用 Blender 时间线索引。此处的标记数不代表缓存播放或烘焙进度。

## 2026-12-19 · R61 · 窗口菜单的修改器耗时（开发中）

- [修改器耗时](development/2026-12-19-performance-window.md)使用 Blender 已有视口计时。仅在常规编辑器菜单和对应热盒开放。

## 2026-12-19 · R60 · 独立显示中的选择约束（开发中）

- [独显拾取约束](development/2026-12-19-isolate-pick.md)共用现有 BMesh 遍历过滤与选择刷新。

## 2026-12-19 · R59 · 通道盒连续录入（开发中）

- [键盘连续输入](development/2026-12-19-channel-keyboard.md)复用原生文本提交和循环。Maya 本机记录支持 Tab 提交，首尾沿用 Blender 循环。

## 2026-12-19 · R58 · 相连面选择角度（开发中）

- [角度约束](development/2026-12-19-pick-angle.md)沿用 Blender 相连面法线判断和视区会话缓存，不给工程增加数据。

## 2026-12-19 · R57 · Shift＋双击定向选段（开发中）

- [定向选段](development/2026-12-19-directed-double-click.md)与选择约束共用已有键图。区分第一击与定向扩展，待功能开发完成后逐项验收。

## 2026-12-19 · R56 · 多物体编辑的点选约束（开发中）

- [多物体编辑与点选约束](development/2026-12-19-shared-picking.md) 复用统一拾取与命中网格的原有遍历，不推导跨网格连接。

## 2026-12-19 · R55 · 空格热盒的 UV 菜单（开发中）

- [热盒 UV 菜单](development/2026-12-19-hotbox-uv.md) 复用已有工具，限定原菜单位置和选项父行，不进入最近命令重放。

## 2026-12-19 · R54 · 面菜单调用原有映射（开发中）

- [面映射](development/2026-12-19-context-face-mapping.md) 配合[受限派发](development/2026-12-19-mapping-dispatch.md) ，让正文与参数分离，保留物体域原有限制。

## 2026-12-19 · R53 · 物体右键的 UV 集入口（开发中）

- [3D 物体右键 UV 集](development/2026-12-19-object-uv-menu.md) 复用原管理器、单层激活与链接查询，保留材质向量网络。

## 2026-12-19 · R52 · 定位集合实例与相机过滤（开发中）

- [定位集合实例](development/2026-12-19-context-instances.md) 使用 Blender 真实集合成员与对象实例关系，保留相机规则，不创建或替换 Maya 装配表示。

## 2026-12-19 · R51 · 从表面着色器新建材质（开发中）

- [新建并指定表面材质](development/2026-12-19-assign-surface.md) 复用原生节点和现有批量指定操作。不加载外置材质库，不替代第三方引擎。

## 2026-12-19 · R50 · 物体右键选择 NLA 片段（开发中）（开发中）

- [选择 NLA 片段](development/2026-12-19-context-clips.md) 通过固定行进入，保留原可编辑网格目标检查。按动作身份与物体集合匹配，父片段为 META 容器。

## 2026-12-19 · R49 · 显示与隐藏控制物体（开发中）

- [按角色显示控制物体](development/2026-12-19-display-target-roles.md) 复用[当前视层可见性与确认名单](development/2026-12-19-visibility-targets.md)。蒙皮以骨架修改器引用为准，不检查每根骨骼的实际权重。

## 2026-12-19 · R48 · 热盒启动共用枢轴（开发中）

- [共用枢轴](development/2026-12-19-shared-pivot-menu.md) 通过 Shift+Q 进入原生编辑，窗口、视图、物体或模式变化时不启动。保留独立旋转／缩放枢轴的不可用提示。

## 2026-12-19 · R47 · 组件选择与返回（开发中）

- [组件菜单](development/2026-12-19-component-entry.md) 复用 [毛发点编辑](development/2026-12-19-particle-mask.md)、[骨架编辑](development/2026-12-19-joint-mask.md) 和 [返回快捷键](development/2026-12-19-mask-return.md)。原生显示和计算行为一并保留。

## 2026-12-19 · R46 · 变换热盒保留 UV（开发中）

- [保留 UV](development/2026-12-19-preserve-uv.md) 包含[热盒开关](development/2026-12-19-transform-uv-menu.md)和[编辑器单层插值](development/2026-12-19-transform-uv-correct.md)。

## 2026-12-19 · R45 · 资产成员、当前集合与标签（开发中）

- [资产成员](development/2026-12-19-asset-members.md) 接通[视区当前集合](development/2026-12-19-current-asset.md)、[原生标签](development/2026-12-19-asset-tags.md)与[成员编辑](development/2026-12-19-asset-links.md)。

## 2026-12-19 · R44 · 原生资产创建与编辑入口（开发中）

- [原生资产](development/2026-12-19-native-assets.md) 包含[集合](development/2026-12-19-asset-collection.md)、[可变换根](development/2026-12-19-asset-root.md)和[编辑器](development/2026-12-19-asset-editor.md)。

## 2026-12-19 · R43 · 物体命名空间编辑器（开发中）

- [命名空间编辑器](development/2026-12-19-object-namespaces.md) 复用原生名称和撤销，分离[改名计划](development/2026-12-19-namespace-plan.md)和[选择及写入](development/2026-12-19-namespace-io.md)。

## 2026-12-19 · R42 · 固定组件枢轴（开发中）

- [固定组件枢轴](development/2026-12-19-pin-selection-pivot.md) 关联[同一网格内的改选](development/2026-12-19-pivot-pin.md)与[工具选项](development/2026-12-19-pivot-panel.md)。

## 2026-12-19 · R41 · 组件枢轴方向（开发中）

- [临时方向](development/2026-12-19-component-pivot-alignment.md) 串接[点击规则](development/2026-12-19-pivot-snap.md)与[工具轴约束](development/2026-12-19-pivot-axes.md)。

## 2026-12-19 · R40 · 网格组件临时枢轴（开发中）

- [组件枢轴](development/2026-12-19-component-pivot.md) 记录[放置手势](development/2026-12-19-pivot-drag.md)、[缓存](development/2026-12-19-pivot-store.md)和[变换中心](development/2026-12-19-pivot-center.md)。暂存于 3D 视区，不写游标或网格。

## 2026-12-19 · R39 · 固定下半区动画轨道菜单（开发中）

- [动画页菜单](development/2026-12-19-anim-bar.md)配合[层操作](development/2026-12-19-track-ops.md)、[批量设置](development/2026-12-19-track-batch.md)和[条带混合](development/2026-12-19-track-mix.md)。

## 2026-12-19 · R38 · 点选资产与软选择范围（开发中）

- [按资产标记点选](development/2026-12-19-asset-pick.md)复用原生物体选择路径。另记[软选择作用范围](development/2026-12-19-soft-global.md)。

## 2026-12-19 · R37 · 世界对称变换（开发中）

- [按世界坐标反射变换增量](development/2026-12-19-world-symmetry.md)配合[交互手势与重放边界](development/2026-12-19-world-transform-gate.md)。不引入插件或新项目数据。

## 2026-12-19 · R36 · 集合关系并排与面板入口（开发中）

- [西北关系区](development/2026-12-19-north-sets.md)接入[活动集合](development/2026-12-19-north-membership.md)与[面板菜单](development/2026-12-19-pane-relationships.md)。补充[颜色轨道归属保护](development/2026-12-19-color-track-ownership.md)。

## 2026-12-19 · R35 · 边环方向键与热盒布局（开发中）

- [方向键和热盒](development/2026-12-19-mesh-walk-hotbox.md) 接入[边环](development/2026-12-19-pick-walk-ring.md)、[超图切换](development/2026-12-19-object-graph-switch.md)以及[渲染三分](development/2026-12-19-north-render.md)。

## 2026-12-19 · R34 · 顶点色关键帧（开发中）

- [顶点色关键帧](development/2026-12-19-vertex-keys.md) 集成[成员标记](development/2026-12-19-vertex-key-members.md)、[原生节点](development/2026-12-19-vertex-key-nodes.md)和[曲线](development/2026-12-19-vertex-key-curves.md)。保持原始颜色可编辑，集中验收见功能开发清单。

## 2026-12-19 · R33 · 顶点烘焙集与预照明（开发中）

- [网格显示菜单](development/2026-12-19-vertex-bake-menu.md)接入烘焙集的指定、编辑以及预照明和选项。首版保留原生采样与输出算法，面级成员归属及第三方导出器对自定义属性的处理另行评估。

## 2026-12-19 · R32 · 超图层级与直接连接浏览（开发中）

- [菜单和选项](development/2026-12-19-hypergraph-menu.md)复用热盒和顶栏来源保护。[关系快照](development/2026-12-19-object-relations.md)不写节点，只列本视层父级、支持的修改器、物体约束和驱动引用。

## 2026-12-19 · R31 · 按相机过滤显示和通道滚动定位（开发中）

- [按相机显示](development/2026-12-19-camera-visibility.md)使用会话内物体与相机身份。只在交互相机视图的物体模式实体和线框中生效。通过移除和清除恢复，保留 Blender 原生集合、渲染和大纲。

## 2026-12-19 · R30 · 网格颜色预览和通道跳转（开发中）

- [顶点色预览](development/2026-12-19-color-preview.md)沿用 Workbench 颜色、材质及独显批次。保留原生渲染和材质节点，独立环境、高光与发光通道继续保留为灰项。

## 2026-12-19 · R29 · 通道盒编辑、连接与影响提示（开发中）

- [直接受影响网格提示](development/2026-12-19-highlight-affected.md)只走交互视窗，不递归遍历依赖图。编辑器、静态通道和变换连接将与其他界面功能一起分项验证。

## 2026-12-19 · R28 · NURBS 控制折线锁长和项目快捷目录（开发中）

- [锁长规则](development/2026-12-19-curve-hull-lock.md)、[菜单](development/2026-12-19-curve-lock-menu.md)、[临时 L](development/2026-12-19-curve-lock-hold.md)以及[快捷目录](development/2026-12-19-project-folder.md) 均已写入源码。曲线仅支持单个本地单用户、静态、开放且无隐藏控制点的传统 NURBS。

## 2026-12-19 · R27 · 参数点混选、变形权重和曲面雕刻副本（开发中）

- [所有参数点](development/2026-12-19-all-parameter-points.md)、[修改器权重绘制](development/2026-12-19-deform-paint-membership.md)和[曲面雕刻副本](development/2026-12-19-surface-sculpt-tool.md) 复用已有采样器、绘制会话及原生模式。

## 2026-12-19 · R26 · 视区显隐与拾取、画幅参考和操作提示（开发中）

- [选择手柄](development/2026-12-19-selection-handle-masks.md)、[图像空物体](development/2026-12-19-show-image-planes.md)、[画幅参考](development/2026-12-19-camera-film-guide.md)与[视图内消息](development/2026-12-19-hud-in-view-messages.md) 使用视区会话状态。

## 2026-12-19 · R25 · 活动项自定义通道、选中着色和图像拾取（开发中）

- [自定义通道](development/2026-12-19-channel-custom-attributes.md)、[选中项着色](development/2026-12-19-viewport-selected-shading.md)与[图像拾取](development/2026-12-19-mask-image-planes.md) 均保留原生数据和菜单路径。

## 2026-12-19 · R24 · 通道显示、层显隐、时间轴刻度和工具包约束（开发中）

- [通道文字与隐藏](development/2026-12-19-channel-display.md)、[层显隐](development/2026-12-19-layer-visibility.md)、[时间轴短刻度](development/2026-12-19-channel-timeline-ticks.md)、[工具包约束](development/2026-12-19-toolkit-constraints.md) 复用原有面板、命令与编辑逻辑。

## 2026-12-19 · R23 · 通道盒受控关键点、禁用和曲线选择（开发中）

- [受控关键点](development/2026-12-19-channel-breakdowns.md)、[通道禁用](development/2026-12-19-channel-mute.md)、[曲线选择](development/2026-12-19-channel-graph-sync.md) 已接入，沿用 Blender 动作槽和原生曲线，未实测。

## 2026-12-19 · R22 · 层行多选、视口分组与多切割（开发中）

- [层行多选](development/2026-12-19-layer-multiselect.md)、[视口分组](development/2026-12-19-viewport-show-groups.md)和[多切割修饰键](development/2026-12-19-multicut-modifiers.md)已合入。后续处理通道盒打键与图表联动。

## 2026-12-19 · R21 · 拍屏类型过滤与晶格点拾取（开发中）

- [菜单](development/2026-12-19-playblast-menus.md)、[拍屏来源](development/2026-12-19-playblast-display.md)、[离屏类型](development/2026-12-19-playblast-types.md)和[晶格拾取](development/2026-12-19-lattice-picking.md)已合入工作分支。接下来继续视窗显示、通道盒层列表及多切割。

## 2026-12-19 · R20 · 相机构图、时间缩放和颜色集编辑器（开发中）

- [相机构图](development/2026-12-19-camera-composition.md)、[关键帧缩放](development/2026-12-19-scale-keys.md)及[颜色集编辑器](development/2026-12-19-color-set-editor.md)已接线。继续拍屏显示过滤和选择交互，不改原生渲染或变形内核。

## 2026-12-19 · R19 · 插件分区、骨骼透显与曲线扭曲（开发中）

- [同栏插件](development/2026-12-19-channel-addons.md)、[X 射线按钮](development/2026-12-19-viewport-bar-xray.md)和[曲线扭曲](development/2026-12-19-curve-warp-copy.md)已进入开发分支。下一步完善相机辅助、颜色集入口和编辑菜单的关键帧操作。

## 2026-12-19 · R18 · 上下常驻区和建模右键菜单（开发中）

- [上下分区](development/2026-12-19-layer-list-contrast.md)、[对象选项](development/2026-12-19-object-menu-options.md)、[组件选项](development/2026-12-19-component-option-routing.md)、[回中](development/2026-12-19-list-center-return.md)、[反馈](development/2026-12-19-viewport-feedback-wrap.md)、[面岛](development/2026-12-19-bevel-islands.md)已经写入开发分支。
- 依照[开发顺序](development/2026-12-19-interaction-worklist.md)继续完成主界面、热盒和建模。逐条验证和整包长测已分阶段后移。

## 2026-12-19 · R17 · 当前集合、命令行草稿与关键帧粘贴

- [当前集合](development/2026-12-19-layer-current.md)、[命令行](development/2026-12-19-status-draft.md)、[软选择反馈](development/2026-12-19-soft-feedback-hints.md)及[曲线粘贴](development/2026-12-19-paste-keys.md)已接入。
- 下一步检查短视窗的反馈和层列表、径向菜单路径、混合面选择的建模命令，保留现有 Blender 数据语义。

## 2026-12-19 · R16 · 侧栏旁的子环定位与通道筛选

- [临边子环](development/2026-12-19-radial-window-edge.md)、[隐藏高亮行](development/2026-12-19-channel-hide-rows.md)、[球形投射控制物体](development/2026-12-19-sphere-cast-targets.md)已接入。
- 接下来处理原生关键帧粘贴的目标范围、底部输入与工具标记菜单，优先确认不会误改其他通道或工程。

## 2026-12-19 · R15 · 显示层列表前移和通道数值复制

- [层编辑器布局](development/2026-12-19-layer-options.md)、[通道盒](development/2026-12-19-channel-visibility.md)、[关键帧网格](development/2026-12-19-snap-key-options.md)、[形态键位置](development/2026-12-19-target-shapes.md)已接入。下一步继续收紧临边子环定位和通道行的显示范围。
- 新增能力按实际宿主语义给名称。保留源工程和原生入口，未解决的跨窗口和整包测试集中记录。

## 2026-12-19 · R14 记住分隔比例、标记菜单与渲染专家

已接通通道盒高度在停靠、浮窗和工作区之间的传递。接下来压缩层编辑器的常驻占用，保留原生控制项，并清理已经接入的工作区选项在灰项清单中的重复记录。保持主界面与交互优先，暂缓跨格式和整包长测。

## 2026-12-19 · R13 上下分隔条、动画页和建模专家布局

已完成分隔条交互、活动轨道、单视区专家工作区及曲线参数选择。下一步让分隔比例跟随通道盒的浮动、停靠和个人工作区保存，仍由 Blender 侧栏负责内容。

## 2026-12-19 · R12 多物体预览、雕刻布局和 NURBS 权重

已接入多选变换预览、雕刻预设、视区几何组和控制点有理权重。接下来细化通道盒上下分区的拖动和恢复，下半区补原生 NLA 操作。继续用 Blender 已有布局和参数实现建模工作流，保留全部原入口。

## 2026-12-19 · R11 显示层右键与当前类型点菜单

[显示层行操作](development/2026-12-19-layer-row-context.md)、[点遮罩](development/2026-12-19-component-masks.md)、[视频序列窗口](development/2026-12-19-sequencer-window.md)、[交换形态键](development/2026-12-19-remaining-options.md)已经整合。接下来处理视区分组开关、常用工作区和通道盒交互。

## 2026-12-19 · R10 通道拖动反馈与视图辅助

[拖动高亮](development/2026-12-19-channel-drag-feedback.md)、[取景辅助](development/2026-12-19-view-frame.md)、[整帧吸附](development/2026-12-19-key-snapping.md)、[增强细节](development/2026-12-19-model-brush.md)已接入。下步补下半区按行右键、视频序列独立开窗、点掩码和交换形态键参数。

## 2026-12-19 · R9 通道与面板操作

[拖选](development/2026-12-19-channel-range.md)、[变换预览](development/2026-12-19-channel-preview.md)、[面板切换](development/2026-12-19-pane-native.md)和[曲线绑定](development/2026-12-19-curve-compatibility.md)已接入。[逐项结果](compatibility/2026-12-19-channel-range.md)记录剩余边界。下一步补通道拖动中的选择反馈、视区取景辅助、关键帧吸附和原生增强细节选项。

## 2026-12-19 · R8 主要操作入口

[工作区齿轮](development/2026-12-19-workspace-options.md)、[Ctrl+F](development/2026-12-19-view-keys.md)、[相机和灯光操纵器](development/2026-12-19-camera-light-handles.md)与[保形副本选项](development/2026-12-19-model-curve-commands.md)已接入，[逐项结果](compatibility/2026-12-19-search-menu-links.md)保留适用限制。接下来做通道名称拖选和视图反馈、面板选择、曲线兼容性。

## 2026-12-19 · R7 右侧栏与视图区

[视图运行状态](development/2026-12-19-viewport-state.md)、[紧凑通道](development/2026-12-19-channel-readability.md)、[修改器输入栈](development/2026-12-19-channel-inputs.md)、[视口 HUD](development/2026-12-19-viewport-hud.md)和[合并选项](development/2026-12-19-model-options.md)已接入。[验证范围](compatibility/2026-12-19-channel-readability.md)保留原问题与修复对比。下一步处理按工作区关联菜单集、视图命令查找、相机灯光控件和已有保形副本的参数入口。

## 2026-12-19 · R6 视图交互和选择关系

[通道操纵器](development/2026-12-19-channel-controls.md)、[两页滚动](development/2026-12-19-layer-scroll.md)、[成员关系](development/2026-12-19-selection-relationships.md)、[工作区删除](development/2026-12-19-workspace-remove.md)、[Home](development/2026-12-19-home-key.md)及[扫掠圆管副本](development/2026-12-19-sweep-curve-copy.md)已接入。[逐项结果](compatibility/2026-12-19-channel-controls.md)记录证据和适用范围。下一步处理空选提示和窄栏轴名、输入栈、热盒视口文字开关与边界边选项。

## 2026-12-19 · R5 右侧编辑与主菜单

[显示层行操作](development/2026-12-19-layer-actions.md)、[保留多选切活动物体](development/2026-12-19-channel-object-menu.md)、[固定插件面板](development/2026-12-19-channel-pinned.md)、[动画窗口](development/2026-12-19-window-animation.md)与[形态键工具](development/2026-12-19-sculpt-target-options.md)已接入。下一步围绕通道中键拖动、显示与动画各自滚动、工作区与当前选择关系继续。[灰项清单](development/2026-12-19-grey-inventory.md)分开处理真实缺项、动态绑定和参数格，先复用现有能力。参考[本批结果](compatibility/2026-12-19-layer-editor-input.md)。

## 2026-12-19 · R4 面板与操作衔接

[右侧常驻双区](development/2026-12-19-channel-layer-split.md)、[UV 边界开关](development/2026-12-19-uv-seam-visibility.md)、[工作区文件](development/2026-12-19-workspace-exchange.md)、[K 拖动时间](development/2026-12-19-virtual-time.md)与建模选项已接入。[逐项结果](compatibility/2026-12-19-workspace-time-display.md)区分开发期实测、人工复核和待做的整包任务。后续继续整理主界面中可直接复用的原生入口、热盒与右键操作，再处理建模参数。UV 专项开发和外部格式保持原有分工。

## 2026-12-19 · R3 按键、选择遮罩与建模选项

[导航和操作](development/2026-12-19-mask-navigation.md)与[逐项结果](compatibility/2026-12-19-viewport-modeling.md)包含默认键、原生入口、适用范围和实测。下一阶段优先完成按住 K 拖动时间、单工作区文件交换、视图显示菜单、中文热盒与曲线选项，再集中逐项检查。UV 专项与外部文件桥接保留原分工。

## 2026-12-19 · 预览后的视图与建模开发

[视图、面板与曲线建模](development/2026-12-19-viewport-modeling.md)的四组功能在同一份代码上完成开发，再按[共用入口、操作、视图区与建模](compatibility/2026-12-19-viewport-modeling.md)逐项记录。原生相机、数据和编辑入口保留。

## 2026-12-19 · 交互预览 R2

交互开发基线和修复已整合到 0f1b5b32c18，见[本地试用与逐项结果](compatibility/2026-12-19-interactions.md)。继续补默认界面和热盒的常用入口，再做建模工具选项。原生内核和已有命令保留。整包长测、升级和外部工程交换仍后置。

## 2026-12-19 · 交互开发基线

主界面、常用按键、热盒与建模入口的四组开发见[功能队列](development/2026-12-19-feature-queue.md)。共用命令在同一份代码上按依赖顺序逐一验证并修复。尚无等价实现的专业功能仍明确标为不可用，UV 专项沿用独立开发线。首版整包长测与外部格式另行安排。

## 2026-12-19 · 视图与建模选项

延续上一组命令。优先统一[工具架与选项](development/2026-12-19-feature-queue.md)的入口，区分正文直接调用、单次参数、持续工具与全局首选项。模型数据尽量复用 Blender 原生结构，保留未修改和兼容路径。开发结束后从共用菜单和分发开始，按功能逐项验证，最后单独交付预览。

## 2026-12-19 · 菜单、工具架与建模调整

[功能队列](development/2026-12-19-feature-queue.md)按文件和快捷键、工作区显示、组件工具分组。继续让主菜单、热盒和工具架共用入口。原生具备的参数先接设置框，行为存在差异时注明副本、修改器或作用范围。开发先行，验收与发布分开记录。

## 2026-12-19 · 延续预览后的交互开发

先接[窗口独立编辑器](development/2026-12-19-windows-editors.md)、[工具返回](development/2026-12-19-paint-return.md)、文件与项目入口，再按[功能队列](development/2026-12-19-feature-queue.md)逐项核对。保留 821b6e67037 的试用目录和已完成结果，新提交另行编译。绘制或雕刻工具的内部参数沿用 Blender，日常调用和结束手势按 Maya 习惯。外部工程交换在最后统一考虑。

## 2026-12-19 · 独立验收

首个本地开发预览 821b6e67037。多人接续先读[使用范围和实测结果](compatibility/2026-12-19-interactions.md)，再对照[待验功能](development/2026-12-19-feature-queue.md)选未覆盖路径。已通过用例复用原结果。已登记真实窗口、后台宿主和逻辑检查的区别。旧版安装和公开下载保持原样。

本轮开发基线 e60f822b8b4。按[逐项记录](compatibility/2026-12-19-interactions.md)继续。开发提交、构建、实际可用范围和安装更新分别登记。

## 2026-12-19 · 功能先行

本轮开发以[集中待验清单](development/2026-12-19-feature-queue.md)为准。先接主界面、热盒、键鼠与工具连续操作，再补建模菜单和参数入口。优先提供 Blender 现成能力，对应范围不同则明确说明。UV 模块由独立开发者负责，Maya 和 Max 文件兼容留到统一处理。开发过程中不启动验收、打包与整机长测。功能阶段完成后按命令和使用场景逐个验收，首个可用版本再处理[整包长测](compatibility/2026-12-18-deferred-package.md)。

## 编辑网格与密集选择集 · 2026-12-18

[Selection 验收](compatibility/2026-12-18-selection-acceptance.md)记录[编辑网格复制](development/2026-12-18-duplicate-command.md)、[组件识别](development/2026-12-18-edit-duplicate.md)、[集合页撤销](development/2026-12-18-set-focus.md)、[稀疏复制](development/2026-12-18-sparse-duplicate.md)、[密集快照](development/2026-12-18-compact-snapshot.md)与[集合写入复核](development/2026-12-18-set-publication.md)。按 M3-07、PR-04、PR-05、PR-08、PR-09、RET-17、MB-21 接续验收。下一步对照 Maya 保存的面书签，在独立工程中核验回写、视窗内过滤、拾取及多窗编辑。当前预览包仅支持对象书签。

## 复制、原生实例与外部引用 · 2026-12-18

[Assembly 验收](compatibility/2026-12-18-assembly-acceptance.md)覆盖[复制身份](development/2026-12-18-duplicate-identity.md)、[多切割接点](development/2026-12-18-junctions.md)、[实例导入](development/2026-12-18-mesh-instances.md)与[共享网格回写](development/2026-12-18-instance-patch.md)、[外部依赖](development/2026-12-18-reference-protection.md)和[Max 整场景引用预览](development/2026-12-18-max-xref-view.md)。以 M3-07、MB-21、BAR-12、PR-09 接续验收。下一步优先对照编辑网格内复制时的成员追踪，核验混合拓扑、重复操作、插件兼容及大场景成本。保持本地独立工程、原件与发布文件分离。

## 原生选择集和多切割 · 2026-12-18

[Workshop 验收](compatibility/2026-12-18-workshop-acceptance.md)新增[Max 命名选择集](development/2026-12-18-max-named-sets.md)、[连续及跨接缝折切](development/2026-12-18-consecutive-bends.md)、[直切与折切混用](development/2026-12-18-mixed-strokes.md)及[实例关系和面角法线](development/2026-12-18-shared-objects.md)。使用 MB-21、BAR-12 和 PR-09 接续验收。后续优先处理可校验的实例共享、外部引用和复杂编辑。保护用户原件及既有选择，保持原生场景、实验样本和正式发布包分离。

## 集合与独立显示 · 2026-12-18

[本版验收记录](compatibility/2026-12-18-isolation-acceptance.md)覆盖大纲反查、姿态集合、中心合并及双视窗独立显示。Maya 原生直传按快速选择集、独立显示书签和面板配置分别核对。按 BAR-10、BAR-12、MB-21、PR-04 继续回归。[多切割经过已入集的边和面](development/2026-12-18-cut-members.md)已核对单面折线、两次直线与原生格式。下一步扩大对象命名集交换、复杂连续切割和插件验证。保留 [Relations 详细记录](compatibility/2026-12-17-relations-acceptance.md)。

## 集合与热盒 · 2026-12-17

[集合关系编辑器](development/2026-12-17-set-editor.md)和[验收记录](compatibility/2026-12-17-groups-acceptance.md)覆盖成员维护、跨对象组合、拓扑追踪、模式切换与后台环切。继续按 MB-21、PR-04 回归。后续从更复杂的生产网格和实机输入扩大范围。

## 组件选择集 · 2026-12-17

[共享集合操作](development/2026-12-17-set-management.md)与[拓扑追踪验收](compatibility/2026-12-17-sets-acceptance.md)覆盖网格编辑、回选、撤销、多对象、原生文件互通与用户字段。保留对象和骨骼的既有路径。下一步优先验证多域组合、更多真实制作资产、复杂切割与大量集合的内存开销，继续按 MB-21 回归。

## 面板与动画 · 2026-12-17

[验收与复跑](compatibility/2026-12-17-panels-acceptance.md)覆盖骨骼工具交接、动态热盒列表、姿态通道、曲线筛选、大纲、快速选择集与时间书签。保留原有绑定、快捷键入口和 Blender 兼容布局。后续从独立工程继续核验客户绑定插件和多屏输入。组件级快速选择集的拓扑和撤销规则见上方验收。格式交换与窗口停靠按原路线继续。

## 工作流批次 · 2026-12-17

[工作流验收与复测](compatibility/2026-12-17-workflow-acceptance.md)涵盖[通道盒](development/2026-12-17-channel-actions.md)、[时间滑块](development/2026-12-17-time-slider.md)、[隔离书签](development/2026-12-17-view-isolation.md)、[视口预设](development/2026-12-17-viewport-presets.md)及[抬头读数](development/2026-12-17-hud-readouts.md)。沿用 Blender 的变换、撤销、渲染及动画系统。手工复测从 RET-14、RET-16、BAR-10、RET-08、MT-23 开始。

[联合验收](development/2026-12-17-workflow-integration.md)把[视图书签](development/2026-12-17-view-bookmarks.md)、[播放范围恢复](development/2026-12-17-time-slider-recall.md)和[绑定通道保护](development/2026-12-17-rig-channels.md)接到同一套测试工程。后续优先在真实项目复核外部引用和插件，评估姿态骨骼通道选择、动态热盒目录和数位板跨屏。保留原有多格式交换计划。

## 当前进度与开发顺序 · 2026-12-18

[Windows x64 下载](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-selection-preview) · [源码 1842dd792f3](https://github.com/AngelHob/AxisMeld/commit/1842dd792f393fab45f0528762fa4c67974da763) · [开发者上手](../CONTRIBUTING.md)

[原生直传和回写](development/2026-12-17-direct-scenes.md)覆盖 .max、.ma、.mb 独立工程，FBX 保留备用。视窗更新包括[底部读数](development/2026-12-17-viewport-feedback.md)、[单列工具箱](development/2026-12-17-single-toolbox.md)和[抬头显示](development/2026-12-17-hud.md)。后续优先验证带外部引用、骨骼和实例的复杂场景，继续缩短大网格交换耗时，分项检查插件着色与动画求值结果。

[Studio 试用验收](compatibility/2026-12-17-studio-acceptance.md)覆盖渲染器、帮助、热盒、切割、剪辑、安装及工程交换。复测从[当前问题](CURRENT_ISSUES.md)开始，先核对固定目录升级、物理多屏与数位板、团队插件组合，再扩大工程复杂度与连续使用时间。保留原有验收编号和手工结果。

## 上一批 · 2026-12-16

[开发者上手](../CONTRIBUTING.md) · [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-endurance-preview) · [验收与校验值](compatibility/2026-12-16-endurance-acceptance.md) · [上一版 Interaction](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-interaction-preview) · [按入口查测试](compatibility/2026-10-12-tests-by-entry.md)

从 `axismeld/phase-2a` 最新提交建分支。要重现发布包，使用 [0968ef00910](https://github.com/AngelHob/AxisMeld/commit/0968ef00910328104e7e12048e3dc7d6b935a796)。发布包基于 Blender 5.4 Alpha，当前处于生产试用阶段。

### 已交付的里程碑

| 里程碑 | 可用能力 | 继续开发前先看 |
| --- | --- | --- |
| [常规工作区](https://github.com/AngelHob/AxisMeld/commit/fb6be61147fb80b1de4669021bd5d681009bd7ea) | Maya 工作区、可保存的个人工具架、原生编辑器入口。沿用已实现的工具交接、热盒、菜单集和输入诊断 | [工作区](development/2026-12-15-maya-general.md) · [切换工具](development/2026-12-15-unified-tools.md) |
| [Docking](https://github.com/AngelHob/AxisMeld/commit/b323c31b516d0e251540f91c30c17d3d8542bfd3) | 页签与整组拖放、边缘停靠、浮窗回并、紧凑顶栏和范围滑块 | [窗口设计](development/2026-12-15-docking.md) · [双屏边界](development/2026-12-15-docking-monitors.md) |
| [Controls](compatibility/2026-12-15-controls-acceptance.md) | 六个专业的界面配置分开维护。两行视图栏、原生回退、按钮编辑、按视图独立显示、本机 Maya 读写 .ma 和 .mb | [专业分工](development/2026-12-15-team-modules.md) · [视图栏](development/2026-12-15-viewport-strip.md) · [交换边界](development/2026-12-15-scene-bridge.md) |
| [默认 Maya](development/2026-12-16-maya-startup.md) | 单一启动入口，偏好决定兼容模式。独立页签历史、浮窗返回、工具架按页恢复和[原生变换控件](development/2026-12-16-viewport-transform.md) | [页签](development/2026-12-16-dock-history.md) · [浮窗](development/2026-12-16-viewport-retention.md) · [工具架](development/2026-12-16-shelf-retention.md) |
| [Continuity](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-continuity-preview) · [源码](https://github.com/AngelHob/AxisMeld/commit/38778c0c8f4b0e2def5dca52dc0c58005c7edc2d) · [视口显示与交互](compatibility/2026-12-16-continuity-acceptance.md) | 视口类型过滤和隔离成员共用菜单、热盒操作。工具架按页移动和插入。修复收拢联动、缩放误触及删区恢复 | [视口](development/2026-12-16-view-continuity.md) · [工具架](development/2026-12-16-shelf-continuity.md) · [停靠](development/2026-12-16-dock-continuity.md) |
| [Workspaces](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-workspaces-preview) · [源码](https://github.com/AngelHob/AxisMeld/commit/29c2b04857ef653143a3458b532afd9c4b821dc0) · [M2 个人工作区](compatibility/2026-12-16-workspaces-acceptance.md) | 独立保存命名副本和最近布局，跨工程恢复分区、浮窗与页签。常规与六套专业预设共用恢复逻辑 | [工作区](development/2026-12-16-workspaces.md) · [配置](development/2026-12-16-workspace-storage.md) · [多窗](development/2026-12-16-workspace-windows.md) · [预设](development/2026-12-16-workspace-presets.md) |
| [M3 属性页签](development/2026-12-16-property-tabs.md) | 按选择显示对象、形状或数据、材质和骨骼。保留通道盒和层及原生完整属性入口 | [窗口回归](BUILD_AND_DELIVERY.md) · [已知边界](CURRENT_ISSUES.md) |
| [Channels](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-channels-preview) · [源码](https://github.com/AngelHob/AxisMeld/commit/a489c05cf961249191f74fd3a8288b0cfc5c9d88) · [M3 通道盒、工具箱与时间轴](compatibility/2026-12-16-channels-acceptance.md) | 直接输入批量赋值，Alt＋单击仅改活动项。双击打开工具设置，最近工具可重新激活。逐帧与按步长跳转分开 | [改动前对照](compatibility/2026-12-16-channel-input.md) · [通道盒](development/2026-12-16-channel-input.md) · [工具箱](development/2026-12-16-toolbox.md) · [时间轴](development/2026-12-16-frame-step.md) |
| [M3 底部命令搜索](compatibility/2026-12-16-focus-acceptance.md) | 从同窗 3D 视图查找当前模式可用命令。没有视图时沿用原生状态栏搜索，控制台和信息仍可独立打开 | [来源与回退](development/2026-12-16-status-search.md) |
| [Focus](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-focus-preview) · [源码](https://github.com/AngelHob/AxisMeld/commit/64f244625140654961b6e723c3f6aa757fa8201a) · [M4 侧栏焦点](compatibility/2026-12-16-focus-acceptance.md) | 三个右侧面板可沿用视图工具、切页和重做键位，编辑时保留框内选字与重做。中文统一为“建模工具包” | [输入范围](development/2026-12-16-sidebar-focus.md) · [窗口回归](BUILD_AND_DELIVERY.md) |
| [Layers](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-layers-preview) · [源码](https://github.com/AngelHob/AxisMeld/commit/3e40d2bfcd16f01c11acb76bf2ad471ca7b52125) · [M3 层编辑器](compatibility/2026-12-16-layers-acceptance.md) | 左侧图标选择成员，Shift 追加。眼睛旁的菜单修改直接归属，保留其他集合和最后一条场景路径。注意渲染影响 | [选择](development/2026-12-16-layer-members.md) · [归属](development/2026-12-16-layer-edit.md) · [窗口回归](BUILD_AND_DELIVERY.md) |
| [Render](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-render-preview) · [源码](https://github.com/AngelHob/AxisMeld/commit/75eb178131d6c040aa048f6e5a7a12ec629700d1) · [M5 Cycles 界面同步渲染](compatibility/2026-12-16-render-acceptance.md) | 恢复渲染结束时的窗口绘图上下文，保留同步调用、异步作业、取消、原生菜单与按键 | [渲染上下文](development/2026-12-16-render-context.md) · [窗口回归](BUILD_AND_DELIVERY.md) |
| [Redock](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-redock-preview) · [M3～M5 操作回归与独立安装](compatibility/2026-12-16-redock-acceptance.md) | [崩溃报告](development/2026-12-16-crash.md)、[左键框选](development/2026-12-16-tool-select.md)、[浮窗回收](development/2026-12-16-redock.md)和[工作区菜单](development/2026-12-16-workspace-popup.md) | [Windows 安装器](development/2026-12-16-installer.md) · [回归入口](BUILD_AND_DELIVERY.md) |
| [Interaction](compatibility/2026-12-16-interaction-acceptance.md) · [源码](https://github.com/AngelHob/AxisMeld/commit/67ead6efccade7165492116343e9f96ccf694eba) | [底栏帮助](development/2026-12-16-status-help.md)、[套索选择](development/2026-12-16-tool-qa.md)、[工具架保存冲突保护](development/2026-12-16-shelf-qa.md)、[重复恢复与工作区名称](development/2026-12-16-workspace-stability.md)、[切换工作区后保留原生警告](development/2026-12-16-open-reports.md) | [代码入口与复跑命令](../CONTRIBUTING.md#interaction) · [已知边界](CURRENT_ISSUES.md) |
| [Endurance](compatibility/2026-12-16-endurance-acceptance.md) · [源码](https://github.com/AngelHob/AxisMeld/commit/0968ef00910328104e7e12048e3dc7d6b935a796) | [连续按键、快速套索与热盒失焦](development/2026-12-16-queued-tools.md)、[浮窗与编辑器配对](development/2026-12-16-workspace-identity.md) | [单进程连续编辑](development/2026-12-16-tool-endurance.md) · [复跑命令](../CONTRIBUTING.md#endurance) |

### 接下来的开发顺序

M3 已交付[层编辑器](compatibility/2026-12-16-layers-acceptance.md)。沿用 Blender 的多集合，直接改动工程，渲染结果随集合归属变化。后续实现保留这一规则。

沿[界面路线](development/2026-12-15-maya-ui-roadmap.md)推进，每批都核对旧入口和用户配置。

优先复核连续操作中会丢失编辑或错误切换工具的路径。沿 TS-08、RD-04、RET-23 交替使用工具键、菜单、工具架和热盒，用实体鼠标与数位笔分别检查连按、失焦、输入框和改键。沿 PR-06 在可公开复现的副本上记录单进程资源趋势，沿 RET-11 对照两个工作区中多扇浮窗的位置和内容。重现问题时保存最短操作顺序、首次异常前后的数据和对照版本。

1. **M3**　沿 RET-18 核对底部命令、工具提示与操作反馈。优先检查窄窗口、多语言、输入框和耗时操作中的状态切换。保留原生命令、时间轴和报告优先级。
2. **M4**　沿 RET-23 对照 Maya，连续使用 Q 套索、W/E/R 变换与热盒。核对焦点、撤销、用户改键、第三方工具和中文术语。发现丢失编辑或快捷键误拦时先补最小回归。
3. **M5**　沿 BAR-05、RET-10 和 RET-25 复测双进程保存、重复恢复、同名异布局和窗口回并。用工程副本核对主文件与库的版本组合，检查缺失警告和信息记录。用[整套工程交接测试](development/2026-12-16-shot-handoff.md)复跑跨目录链接、换图、工作区切换与重开出图。在实际设备检验跨屏、驱动、插件、Maya 往返和独立安装。保留失败样例与回退方法。

### 可并行领取的验证任务

先按 RET-22～25 复测报告隐私、拖动与修饰键、浮窗返回和工作区改名。分别验证安装器与 ZIP，保留旧安装和用户配置。按 RET-21 复测同步渲染、结果更新、重绘和取消，分别记录实际后端、驱动和设备。按 RET-19、RET-20 核对成员选择、直接归属、共享场景、撤销、重开和渲染影响。按 RET-17 复测三页悬停、文本重做、用户改绑与原生回退。按 RET-18 复测底部搜索、取消、撤销、控制台和信息窗口。按 RET-14～16 复测通道盒多选与撤销、双击和最近工具、逐帧与播放选项。按 RET-09～13 检查命名副本、重启与工程优先级、浮窗与页签、七套预设和属性页签。继续核对 RET-01～08，复测自有插件、旧启动文件和真实多屏。旧 BAR 条目里原生界面切换以 RET-04 的偏好入口为准。P1 可同时准备设备和工程副本，发现会丢失编辑或原生入口的问题优先修复。下表给出建议拆分，不代表已创建 GitHub Issue 或已分配人员。

| 优先级与任务 | 先做什么 | 完成条件与提交证据 |
| --- | --- | --- |
| P0 · 视图栏和工具架 | 先复现 [BAR-09～11](../tools/testing_site/catalog.json)，再覆盖 BAR-01～08。测试精简与原生布局、Ctrl 和 Shift、禁用按钮、个人页、第三方标题栏回调 | 附旧入口到新入口的对照、正常与窄窗截图、重开结果及回归用例。任何旧操作不可达或配置被重写都要修复 |
| P0 · 停靠和恢复 | 按 DOCK-01～20 验证单页与整组、跨屏拖出与回并、失焦取消、布局锁和工程重开 | 同类编辑器的不同实例保留视图和状态。跨屏记录显示器布局、缩放、移除和恢复方式，分开报告模拟通知与实体断连 |
| P1 · 工具和输入 | 对照 Maya 2026.2，在工具栏、菜单、热盒和快捷键间连续换工具。覆盖切割、挤出、变换预览、空选和 Esc | 记录几何、选择、撤销步数及手柄松开时机。检查其他编辑器、普通键位与改绑插件。保留真实鼠标和数位笔结果 |
| P1 · 工程和交换 | 以 BAR-12 和 PR 系列为起点，用脱敏副本测试链接库、保存恢复、静态网格、选中导出、动画及材质 | 在接收端重开，核对尺寸、拓扑、UV、帧率、外部资源和源文件。逐项标明丢失、烘焙或不支持的内容 |
| P1 · 独立构建 | 在另一台 Windows x64 机器从指定提交拉取依赖，完整构建、安装、打包并重新解压 | 记录环境、提交、依赖、校验值、原生和界面结果，按[独立交付流程](development/2026-12-15-reproducible-windows.md)保存证据。未实测的机器保留待验证 |

### 范围与验收口径

- 保留全部既有能力。对照上一版 655 个命令 ID、707 个工具架可用键、25 个菜单动作、46 个工具与创建入口、24 个编辑器和视图入口，还要实际试用找回路径。个人重复项、原生菜单和扩展入口均需保留。
- 独立显示目前按对象隔离，编辑模式下仍显示该对象的其他组件。组件级隔离与动态书签未完成。Maya 交换需要本机授权和 FBX，复杂场景可能有损失。[3ds Max 2026.3](development/2026-12-17-max-exchange.md) 已用独立工程实测双向交换。后续补充复杂骨骼、插件材质、外部引用和其他版本。
- 继续优先处理 UI、交互、快捷键及中文。新增建模、骨架、蒙皮和 UV 算法维持暂停。专业模块独立维护的范围是界面和入口，详见[暂停清单](development/2026-12-15-pending-work.md)。
- [公开目录](https://angelhob.github.io/AxisMeld/)共 572 项，当前 555、历史 17。保留 47 条历史已测标记，其中当前有效 45 条，当前待人工确认 510 项。自动化通过只记入验证记录。

## 历史阶段记录

以下各节按当时的版本保留。旧的“当前”、统计和排期只对应所在批次。

## 2026-12-15 · 工具栏、热盒和菜单切换

[本批优先开发](development/2026-12-15-pending-work.md)已完成。对照 Maya 2026.2 验证鼠标、菜单、连续编辑与撤销，补齐 F4 原生入口、简中词条和实时键位诊断。手柄仍遵循[松开再切](development/2026-12-15-drag-keys.md)。[验收记录](compatibility/2026-12-15-unified-tools-acceptance.md)包含已知差异及待人工验证内容。

## 2026-12-15 · 确认编辑与切换工具

[工具交接](development/2026-12-15-tool-handoff.md)已移入窗口管理器。参照 [Maya 实测](compatibility/2026-12-15-maya-tool-comparison.md)继续验证手势、按键时机与旧操作结束条件。保留现有建模算法。

## 2026-12-15 · 工具切换与 Maya 中文术语

[工具确认逻辑](development/2026-12-15-tool-switch.md)和[中文对照](development/2026-12-15-maya-terms.md)已覆盖常用键盘建模流程。后续复核更多工具的启动、预览、切换与撤销，保留原生入口和专用输入。第三方自管交互仍需单独验证。

## 2026-12-15 · 视窗显示与生产试用

[视窗操作](development/2026-12-15-panel-display.md)与跨进程文件检查已交付。按[试用指南](development/2026-12-15-windows-pilot.md)在项目副本验证设备、扩展与交付链。当前 5.4 Alpha 试用范围不能外推到所有生产项目。

## 2026-12-15 · 属性与通道切换

[四模式键位与单向入口](development/2026-12-15-attribute-channel.md)已交付。保留原生属性、变换栏、固定目标、用户搜索和其他编辑器键位。旧版菜单及工具侧栏逻辑延续。

## 2026-12-15 · 手动切换菜单集

[F2～F6](development/2026-12-15-menu-sets.md)手动切换五组视窗菜单，保留工作区、选择和原生菜单。继续核对紧凑标题栏与编辑器入口，未适配功能保留灰项。上版[原生菜单切换和折叠恢复验收](compatibility/2026-12-15-gesture-feedback-acceptance.md)记录基础版本的覆盖范围。

## 2026-12-15 · 视窗菜单、原生入口与交互

[热盒中心和侧栏折叠](development/2026-12-15-gesture-feedback.md)与键位回归完成后，开始[工作区界面对齐](development/2026-12-15-viewport-menus.md)。默认按 Maya 习惯分组，原生菜单同窗可切回。保留 Blender 各编辑器、工作区与原有调用。后续按原生入口、模式与 Maya 对照逐项检查界面，不自动启动新功能适配。

## 2026-12-15 · 右侧工具面板、空白右键与返回保护

[三种变换工具的选项](development/2026-12-15-tool-sidebar.md)使用现有右侧工具页，再次调用时恢复侧栏。工具灰项的解释按用途区分，保留实际未适配状态。

[无选择、无命中右键](development/2026-12-15-empty-rmb.md)采用 Maya 2026.2 的双向布局。南侧原生全选可撤销，北侧完成工具缺少可统一提交的事务，保留灰项。W 子环返回后原地松键保持朝向。继续核对交互和双语提示，新算法暂停。前一版 P-08、C-07 的空白回退仅作历史记录。

## 2026-12-15 · 停留展开和 Q 选择菜单

[径向停留](development/2026-12-15-radial-dwell.md)和[实测目录回归](development/2026-12-15-root-catalog-check.md)已进入原生构建。Q 按用户决定使用 Maya 2026.2 的四向根菜单，选择子环保留框选和清空。此前 9 月八向参考仅作历史。当前实测范围内的菜单目录保留 61 个独立参数入口记录。空白无目标右键仍按 P-08、C-07 的原生回退约定执行。继续 UI、交互与键位优先，建模、绑定和 UV 新算法暂停。

## 2026-11-24 · 外部交互实现筛选

[MWK 与 Maya 原生核对报告](development/2026-11-24-mwk-maya-migration-audit.md)已归档。本次为研究，未改变当前交付版本。下一候选是径向子菜单“快穿不误开、停留后展开”的最小规则与轨迹测试；其余先用菜单对照数据和故障输入场景补验证，不整体替换布局或状态机。精确停留阈值、Esc 与 Space→File 父层行为尚未标定/核实，不作为已确认的 Maya 契约。新增算法仍暂停，已有人工待测状态不变。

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

状态核对日期：2026-10-13，首批 GUI 收敛开始时已拉取并核对远端基线 `b9d0977557c6e2991810bc91f3f9d6b117a16eb8`；首批历史结果见[GUI 验收](compatibility/2026-10-11-gui-completion-acceptance.md)，后续提交以远端为准。本文件是当前路线入口；旧日期的规格保留设计与证据，不代表当前完成度。

**当前交付（2026-10-13）：中英文界面完整预览已发布。** 标签保留 `axismeld-2026.10.12-bilingual-ui-preview`；仅 `en_US`/`zh_HANS`，默认英文。原生简中词库与补词覆盖热盒、菜单、Options、灰项说明和内置 Rigify；测量与显示同文，实际数据名称及 18px 伴随列表保持。[双语设计](development/2026-10-12-bilingual-ui.md)和[本批验收](compatibility/2026-10-13-bilingual-ui-acceptance.md)记录边界。

最终新原生 build-attempt-03 和干净安装通过，安装清单 6,529 个文件、候选 153 项选定资源；原生 2 组 114 项、Python 7 组 90 项通过。真实翻译运行时覆盖 3,737 个固定源词，129 项原生按钮检查及英文往返通过。旧偏好 baseline-05 的 5 种种子与 verify-04 的 7 次新进程验证全部通过。 既有 hotbox-repost/context-entries/tools 三套回归和最终双语 GUI 的 52 条记录通过。中文说明在 840×480、150% 下全长 3 行可读，200% 无空白时不新增说明像素，真实全屏恢复后重新显示；英文 100%/150% 的伴随列表为 18/27px，方向按钮相对既有基线不变。

完整[双语预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.12-bilingual-ui-preview)已公开发布；功能/native 源码 `e0c4bd7f90ebc3a6016b1c934b1f4d15c42d556e`，运行 EXE 与本批验证相同。6,532 个发行文件、153 项选定资源、独立解压/工厂启动、匿名下载和公开包 3,737 源词运行时已核验。Pages `af31ae30e55c79781b3ff42e8d811d2f71ca7725` 的六个公开资源逐字节一致。 身份见[发布快照](compatibility/2026-10-13-bilingual-ui-preview-snapshot.json)，人工 BI 项保持待测。

**上一已核验交付（2026-10-11 18px companion preview）：热盒下方列表 18 像素预览已发布。** 仅将热盒下方伴随列表及其级联普通行高设为 18 逻辑像素（100% 界面缩放），Options 宽 18、细分隔 4.5；文字、图标、列宽和留白沿 18/24 的局部比例同步，高 DPI 保持 Blender 界面缩放规则；周围方向按钮、四视图间隔、主热盒栏及普通原生菜单保持原尺寸。完整条目、底部避让和说明无空间时隐藏的规则保持，不折叠、不滚动，不随窗口继续缩小。 沿用 Blender 5.4 Alpha 固定上游 `754ebe3c4b4e1402a159df6e1e58823cc93ef887`，本批未再次合并上游。6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过。[下载新版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.10.11-18px-companion-preview)，源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`；匿名下载、干净解压及工厂启动已核验。详见[本批验收](compatibility/2026-10-11-18px-companion-acceptance.md)与[发布快照](compatibility/2026-10-11-18px-companion-preview-snapshot.json)。本批 Pages `b448822d223e` 的 6 个公开资源逐字节核验通过。公开目录 345 项（当前 331、历史 14），47 项仅历史已测，当前初始未测 284、全表初始未测 298；最新标记 GU-28。既有编号与人工结果保持，自动化不替用户勾选。新增建模、Skin/Skeleton、UV 算法继续暂停。

## 1. 目标与当前基线

AxisMeld 是可独立拉取、构建、运行的 Blender 衍生版本，以 Maya 2026 默认工作流为参照，优先改进建模、选择、导航、热盒与后续 UV；Rigify 和 Rigging 已纳入原生模块。继续使用 Blender 的数据、依赖图、渲染、文件格式及扩展生态。

| 入口 | 当前内容 |
|---|---|
| 开发源码 | [AngelHob/AxisMeld 的 axismeld/phase-2a](https://github.com/AngelHob/AxisMeld/tree/axismeld/phase-2a)；首批 GUI 收敛的历史起点为 `b9d0977557c6e2991810bc91f3f9d6b117a16eb8`；当前交付见下行，后续以远端为准 |
| 默认分支 | `axismeld/integration`；目前承担仓库首页入口，**未包含最新开发实现**，不能直接用它继续功能开发 |
| 当前公开试用包 | [Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-unified-tools-preview) · [验收记录](compatibility/2026-12-15-unified-tools-acceptance.md) · [源码与校验值](compatibility/2026-12-15-unified-tools-preview-snapshot.json) |
| 本批交付验证 | 6534 个发行文件、156 个指定资源。22 组安装版窗口测试。匿名回读复测 9 组窗口事件与定时恢复。6 个网页资源与发布分支一致。 |
| Blender 基线 | `754ebe3c4b4e1402a159df6e1e58823cc93ef887`，Blender 5.4.0 Alpha；Windows 库固定 `aa0c5db72fa9488bb685bdddbede780d19f483f5`，不代表未来浮动 main |
| 测试门户 | [GitHub Pages](https://angelhob.github.io/AxisMeld/)，源码 `tools/testing_site/`，部署分支 `gh-pages` |
| 交接与问题 | [新机器接续](HANDOFF.md) · [可复制提示词](CODEX_HANDOFF_PROMPT.md) · [当前问题](CURRENT_ISSUES.md) · [构建与交付](BUILD_AND_DELIVERY.md) |

当前是开发预览版。自动化通过、菜单可见、历史“已测试”和生产可用性是四个不同状态；不给出混合这些口径的完成百分比。

## 2. 已交付到哪里

| 模块 | 当前已交付 | 仍需区分的边界 |
|---|---|---|
| 基础发行与输入 | Windows x64 原生构建、AxisMeld 标识、Maya 键位预设、语义命令与分层配置 | 不是全平台稳定版；个人配置不得进入公开默认值 |
| 导航、操纵器与热盒 | Alt 导航、轴选择后中键拖动、单/四视图、Space/QWER/组件/上下文建模与创建热盒；转换/当前工具/History、只读预选、临时吸附和 File 跨窗释放；图标、单选组、外延划选及伴随菜单整理 | 真实手感、高 DPI、窄视窗与第三方冲突仍按清单验收；不重新推翻四视图热盒基准 |
| 建模菜单与 M3 覆盖 | 全局 Blender 栏保留；Modeling 视窗七根菜单；原生功能分类接入、Maya 正文/Options 保留、缺失项灰显 | M3 是映射、可用原生能力和缺口计划的交付，**不是 Maya 所有建模算法完成** |
| Rigify 原生化 | 内置模块自动加载；创建、生成、偏好、Feature Sets 与重载生命周期已有验证 | 不再按可启停插件开发；复杂生成器及真实变形仍需人工验收 |
| Rigging 工作区 | 默认资产新增 Rigging；Skeleton/Skin 两根；9 个真实 Blender 入口；保留 Maya 82 条正文和 33 个 Options | A1 已适配一次 Normalize Weights / Prune Small Weights（含独立 Options），余下 80 正文/31 Options 仍灰显；原生 Weights 与新适配分开记账 |
| 公开测试与反馈 | 可下载预览包，稳定测试编号，本浏览器记录与 JSON 导出，GitHub Issue 反馈 | 网页勾选不会自动上传或跨设备同步；不是共用云数据库 |

建模菜单映射当前保留 **392 条 Maya 项（231 正文、161 Options）**，其中 85 条有执行绑定、307 条灰显。这是七根建模菜单的目录统计，不能与 M3 语义命令数或整套 Maya 功能数相加。详见[去向清单](compatibility/maya2026-workspace-menu-routes.json)。

Rigging 已发布验证包括 57 项针对菜单测试、8 个独立 Blender 进程及布局关系检查、实际 GUI 操作/撤销和发布包独立启动。这里只引用已发布证据，**本次文档整理没有重新宣称全量功能回归通过**。公开摘要见[交接快照](compatibility/2026-09-17-handoff-snapshot.json)。

9 月 17–18 日的历史进度：A1 已发布一次 Normalize/Prune 及独立 Options；9 月 18 日独立 Windows 环境完成源 `33dd3a3e591b` 的原生构建、干净安装、所选五组 1,982 项 CTest、20 项 Runtime 及指定显示条件下的 GUI 验证，详见 [CHANGELOG](CHANGELOG.md) 和 [构建记录](BUILD_AND_DELIVERY.md)。当时没有另发该 native 的试用包，Skin 包复用 `617986ac1841`。后续历史批次已另发完整新 native GUI preview，已核验公开版本见本页开头；跨机全链自动化仍是独立工程边界。

## 3. 开发顺序

**2026-09-29 用户更正：先完成 UI、交互和快捷键对齐，暂停新增功能。** 这取代同日较早的“A2 Influences 下一批”建议。已实现的 A1 和其他原生能力继续保留；灰项不删除、不错误绑定，也不为了让快捷键可用而新增算法。当前范围是已有工作区、菜单、热盒及输入层，不扩展到全套 Maya 动画、FX、渲染功能。

当前阶段见 [UI、交互与快捷键收敛](development/2026-09-29-ui-interaction-shortcuts.md)。以 Maya 2026 默认配置和仓库已核实参考为基线，保留用户明确选择的 Blender 工作区/全局栏与菜单归纳。每批检查当前实现，先修有证据的差异；个人键位覆盖和其他 Blender 预设保持独立。

双语完整包与公开交付已核验，接续优先处理按入口人工验收和有证据的 UI/输入反馈。本地运行时、旧偏好迁移、GUI、几何及 88 项 Views 净间隔比较已通过；翻译覆盖不代表所有灰项能力已实现，不因此恢复新算法。

| 顺序 | 当前交付批次 | 工作内容 | 完成标准 |
|---|---|---|---|
| U0 当前范围实现完成 | 当前菜单、输入及参考证据 | 当前生成键位已有可复现审计；固定菜单/参考逐项核对，记录上下文、按下/按住/松开、冲突与测试编号 | 每项可追到当前源码及依据；明确已适配、保留差异、灰占位与待人工验收；最终验证状态见本页开头 |
| U1 当前范围实现完成 | 菜单与布局 | 正文、分组、层级、图标、右侧齿轮和工作区归属已整理；热盒伴随菜单完整显示，下方空间不足时底部对齐 | 保留七根 Modeling 及 Edit Mesh 内的 Vertex/Edge/Face；Rigging 菜单结构齐全；缺失功能灰占位；不靠折叠、滚动或删项掩盖问题 |
| U2 当前范围实现完成 | 热盒与鼠标交互 | 四视图二级热盒作标杆；外延划选、父子返回、取消/释放、边缘避让、QWER 持键反复唤出与 File 精确跨窗释放已实现 | 实际间距与事件序列有回归；实体鼠标、显示缩放和复杂生产场景仍待人工验收，不误改对象或选区 |
| U3 当前范围实现完成 | 快捷键与上下文冲突 | 已有命令默认键、组合键、别名、临时状态恢复、原生 fallback 和用户覆盖已核对；需要新算法的键后置 | 默认与有效生成键位一致；冲突可解释，失败/取消不残留状态，不抢其他编辑器或插件键；人工和自动结果分别记录 |

实现完成、自动回归、人工手感验收和包发布分别记录；当前范围的实现完成不等于人工验收完成或所有 Maya 算法已实现。完成本批交付后先报告边界，由用户决定恢复哪批功能，不自动跳回 A2。

2026-10-11 首批补齐 Ctrl+RMB 转换、Ctrl+Shift+RMB 当前工具、Edit 空选择只读预选与原生取消恢复、A+LMB History 操作及 X/V/J 临时吸附；修复九个空动态目录与 Grease Pencil 误过滤。Space → File 的 Open Scene / Save Scene As 复用原生确认链，用精确调用 token 将仍归热盒所有的松键交给对应文件窗口，不扩大到其他 File/Window 入口或继承快捷键。所有当前固定目录逐级核对，原 18+2 条输入参考已闭合。见 [File 设计](development/2026-10-11-file-window-release-design.md)及 [GUI 验收](compatibility/2026-10-11-gui-completion-acceptance.md)。

当前生成输入表为 58 默认命令、60 条含别名绑定、7 个操纵器辅助入口、3 个原生模态持键入口、499 条原生继承、45 条移除、187 个受保护 keymap；基准/生成 keymap 为 281/282。原生继承不宣称 Maya 等价；缺失底层能力继续保留明确边界。

之前完成的 Object Mode/Mesh 插件冲突提示修复保持；IN-01～IN-03 与 GU-01～GU-13 全部待人工验收。新原生代码必须使用对应新构建；旧 Skin 包不适用。最终自动回归和包发布状态统一见本页开头。

以下保留已交付历史和功能积压，**不是当前实施队列**；后置项的具体语义与算法仍需独立核实：

| 顺序 | 交付批次 | 工作内容 | 完成标准 |
|---|---|---|---|
| A0 已整理 | 可从 GitHub 恢复工作 | 统一路线、问题、分支、构建和提示词，公开经过筛选的发布指纹；清除陈旧首页状态 | 新代理无需聊天记录即可找到正确源码、资产、测试和下一任务；新机器实测仍单独记录 |
| A1 已实施 | Skin：归一化与小权重清理 | 审计 Normalize Weights / Prune Small Weights；明确骨架、顶点范围、锁定、零权重与阈值；接入可证明的原生适配和独立 Options | 实际权重结果、无关顶点组保持、失败无修改、一次 Undo、参数入口和真实菜单路由有测试；差异明确可见 |
| A2 暂缓 | Skin：影响骨与绑定管理 | 恢复后建议先 Remove Unused Influences，再 Add Influence、Remove Influence；Bind/Unbind 独立后续处理 | 扫描全网格而非当前选区；不误删锁组、非变形组或其他用途引用；组索引变化、无效上下文及一次 Undo 有验证 |
| A3 暂缓 | Skin：镜像与复制 | 明确源目标、方向、骨名匹配、拓扑/空间映射及锁定处理，适配 Mirror/Transfer | 对称/非对称、同/异拓扑、不同变换及一次 Undo 可验证；保留 native Blender 参数差异 |
| A4 暂缓 | Skeleton 常用操作 | 在现有 Edit Bones/Pose/IK/Rigify 上按使用频率补 Joint 创建/插入/镜像/定向等语义映射 | 区分 rest/pose、bone roll/关节定向、连接/父子关系；不能仅改标签认定算法相同 |
| B1 暂缓 | 建模剩余功能缺口 | 按 M3 现有计划 ID 保留高频灰项、Options 和严格上下文限制，待恢复后再适配 | 逐项记录 exact/adapted/unsupported、结果/撤销/参数与可达性；不删除未实现占位来减少问题数 |
| B2 分流 | 动态目录 | 现有菜单显示、层级及输入缺陷归 U1/U2；新增材质、集合、历史/输入输出数据提供器暂缓 | 空/非空/失效对象有证据；动态内容不能冻结为某次 Maya 场景实例；无实现时保留明确灰占位 |
| C1 后续独立阶段 | UV 基础 | UV 工作区与输入、组件/shell 选择、Cut/Sew/Move and Sew、分裂/缝合 | 使用原生 Mesh/BMesh/UV 数据；快捷键范围、Undo、保存重开和热盒回归通过 |
| C2 | UV 生产能力 | Align/Straighten/Orient/Stack → Unfold/Relax/Pins → Layout/密度/间距/UDIM → 检查诊断与预设 | 分阶段性能与结果测试，避免 UI 和算法耦合；每段都可独立使用和回退 |
| D 持续工程 | 构建、回归与上游维护 | 新机器全链验证、统一打包、针对性测试入口、依赖固定、上游接缝审计；以后再扩展其他平台 | 干净安装、源码/二进制/资源对应、许可证、公开下载与测试版本一致；不以一次本机成功声称可复现构建 |

A1 的语义审计、实现及验证见[Skin 权重整理](development/2026-09-17-skin-weight-cleanup.md)。已开放两项一次操作，当前不继续扩展 A2。Native `Normalize` 只把单个组最大值缩放为 1，不能映射为 Maya Normalize Weights；A1 已审计 `Normalize All` 和 Clean 的范围/锁定差异，使用明确保护的 Mesh/BMesh 适配。Maya Disable/Enable/Post 是持续模式，不是一次性归一化。Clean/Smooth/Limit Total 也不能直接宣称与 Maya 的 Prune/Smooth/最大影响数约束等价。

用户新报告的数据损坏、崩溃、错误命令或严重误触仍优先修复；修复已交付能力不等于恢复新增功能。构建与发布工作仅作为当前 UI/输入验证和交付所需的支撑。

A2 的后置设计线索保留：Remove Unused Influences 需明确全网格没有非零权重的变形骨组如何清理，并保护组锁和其他使用者；不能复用 A1 仅可见/选中顶点的快照。该功能尚未实现，也不在当前 UI/输入阶段展开。

## 4. 已确定的产品约束

1. 保留原生 Blender 全局菜单与 Workspace 栏；Modeling 只保留 Mesh、Edit Mesh、Mesh Tools、Mesh Display、Curves、Surfaces、UV。Vertex/Edge/Face 在 Edit Mesh 内；不恢复 Deform/Generate 根，变形通过 Modifier。
2. 方向动作放紧凑热盒，设置/选项/深目录用原生菜单。四视图二级热盒是布局和操作标杆；五行实际按钮净间距、中心取消区、缺席方向和外延命中一起验证。伴随菜单不靠折叠/滚动压缩，下方放不下时底部对齐。
3. 每项使用统一 Blender 图标，Options 齿轮右侧对齐。保留 Maya 已核实的层级、分组、正文和 Options；灰占位不执行、不写 Recent、不制造 Undo。正文重复执行不能当作 Options。
4. 复用真实 Blender Menu/operator 宿主和插件回调；保留上下文、选区、poll、调用方式、取消与 Undo。不能为启用按钮而暗中换对象、全选或切模式。
5. Rigging 是原生工作区，Rigify 是内置模块；不向旧文件或个人 startup 自动注入布局。仍按用户明确决定搁置 [AXM-COMPAT-001](compatibility/global-object-scale.md)，不自动重启全局缩放改造。
6. 界面语言仅英文和简体中文；英文目录/稳定 ID 与数据名称保持，翻译在显示边界发生。菜单测宽、绘制和说明排版使用正确上下文的同一译文；不能为中文压缩而缩小 18px 行高或改变 Views 间隔。

## 5. 验收与每批交付

公开目录为 394 项（当前 380、历史 14），保留 47 项历史已测标记；当前初始未测 333、全表初始未测 347。本批新增 49 项 BI 验收，新增标记共 50 项（含保留 GU-28）。既有编号与人工结果保持，自动化不替用户勾选。 本地网站 14 项浏览器检查通过，公开 Pages 六资源逐字节核验通过。访客记录独立保存，不据自动化代替人工验收。

每批完成顺序：更新设计 → 实现 → 与改动相称的静态/结果/真实事件或 GUI 验证 → 记录未覆盖人工项 → 更新 [CHANGELOG](CHANGELOG.md) → 提交推送并核验远端。验收变化时同步 Markdown 清单与公开 catalog；发布新版时绑定确切源码 SHA、校验包内资源、重新解压启动，再更新 Pages 构建版本。自动测试不改变人的测试结果。

## 6. 源码与证据入口

| 领域 | 首读文件 |
|---|---|
| 命令、配置与键位 | `scripts/modules/axismeld/commands.py`、`profiles.py`、`keymap.py`、`adapter.py` |
| 当前输入审计 | [生成对照](compatibility/current-input-audit.md)、[完整快照](compatibility/current-input-audit.json)；生成器 `tools/utils/axismeld_input_audit.py`，用 `--check` 检查漂移 |
| 热盒目录与交互 | `scripts/modules/axismeld/hotbox_catalog.py`、`hotbox_runtime.py`、`tool_hotbox.py`；[热盒约束](development/2026-09-14-hotbox-reference-contract.md) |
| 建模执行 | `scripts/modules/axismeld/modeling_registry.py`、`modeling_adapter.py`、`modeling_*_ops.py`；[M3 对照](maya-mapping/2026-09-14-m3-modeling-coverage.md) |
| 菜单与原生归类 | `menubar_reference.py`、`workspace_menu_catalog.py`、`workspace_native_groups.py`；`scripts/startup/bl_ui/space_axismeld_menubar.py` |
| Rigging/Rigify | `rigging_workspace_catalog.py`、`scripts/startup/bl_ui/space_axismeld_native_rigging.py`、`scripts/modules/rigify/`、`scripts/startup/rigify_builtin.py` |
| 双语显示与迁移 | [双语设计](development/2026-10-12-bilingual-ui.md)、`scripts/modules/axismeld/translations.py` 与补充词库、`source/blender/blentranslation/intern/blt_lang.cc`；`tests/python/axismeld_translation_catalog_test.py`、`axismeld_bilingual_ui.py`、`axismeld_bilingual_language_migration.py`、`axismeld_bilingual_events.py` |
| 默认布局与所有权 | `release/datafiles/startup.blend`、`source/blender/editors/screen/workspace_edit.cc`；[Rigging 设计和验证](development/2026-09-17-rigging-workspace.md) |
| 人工验收与公开页面 | [总清单](compatibility/2026-09-14-manual-test-ledger.md)、`tools/testing_site/`；生成器 `tools/utils/axismeld_public_test_catalog.py` |

新机器第一步按 [HANDOFF](HANDOFF.md) 核对分支和启动基线，先检查当前 GUI 验收回执、输入/菜单导出是否漂移，再处理实际反馈；不要重做本批入口和审计，也不要自行恢复 A2 算法。

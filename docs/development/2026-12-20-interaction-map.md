# 从用户操作找到实现

这一页把交互开发线的源文件、用户选择和当前限制放在一起，方便不同开发者接续。分支为 `axismeld/phase-2a`。请用自己检出的提交和[更改日志](../CHANGELOG.md)确认实际范围。R 编号用于关联开发记录，不代表程序版本、通过数或完成百分比。

## 现在做什么

沿用[开发顺序](2026-12-19-interaction-worklist.md)和[模块边界](2026-12-15-team-modules.md)。当前优先完成主界面、按键、空格热盒、标记菜单和建模工作流。先修共同的输入、来源和取消，再接各操作器。确认 Blender 已有能力。没有相近能力时，查找可再分发的最小实现并记录许可和依赖，最后才自行实现。功能差异写在标签、提示和设计里。

首版主界面与建模入口已转入[逐项验证](../compatibility/2026-12-20-interaction-preview.md)。从共同入口开始，同一来源、相同结果的路径复用证据。只对受影响的入口和新场景运行检查，图形程序串行使用独立配置。保留[之前的实窗证据](../compatibility/2026-12-19-interactions.md)及旧失败。整包长测、专业模块和格式往返仍按各自清单延后。

## 近期入口

[主界面交互开发索引](2026-12-20-interaction-index.md)按手势连接后续各批实现文件。新工具从[插入循环边](2026-12-20-loop-placement.md)、[局部路径](2026-12-20-loop-auto.md)、[双侧偏移](2026-12-20-offset-drag.md)和[中键滑动边](2026-12-20-slide-source.md)接续。前两种循环边共享按下到确认的流程，滑动边保留 Blender 变换工具入口。注意区分工具属性、键图参数和本次调用副本。

## 用户动线

| 要改的操作 | 从这里进 | 尽量复用的边界 |
| --- | --- | --- |
| 工作区、菜单集、按钮、视窗两行栏 | [工作区交换](2026-12-19-workspace-exchange.md)、[状态行](2026-12-20-status-row.md)、[视窗按钮](2026-12-20-panel-icon-bar.md) | F2 至 F6 仅切换菜单集。保留平铺、标题栏横向滚动与全局、枢轴、吸附等原生文本宽度。兼容界面由首选项开启 |
| 从虚线撕出菜单 | [撤销记录](2026-12-20-pixel-move-window.md)、[松键刷新](2026-12-20-posted-palette-refresh.md) | 分离窗保留原视图。原生操作自己创建撤销步骤。 |
| 加减和管理个人工具架 | [按钮和分隔线](2026-12-20-shelf-organize.md)、[原生工具](2026-12-20-toolboxdrag.md)、[热盒正文](2026-12-20-shelfhotbox.md)、[参数格](2026-12-20-shelfhotoptions.md) | 工具架条目和原始命令分开。添加、拖动及取消均不得执行命令。原生工具只收已登记 ID |
| 右侧竖签与浮窗 | [停靠](2026-12-15-docking.md)、[页签导航](2026-12-20-sidebar-navigation.md)、[找回工具设置](2026-12-20-toolsettingsfocus.md) | 共用当前工作区和来源窗口，已分离时找回原窗口。界面锁定和显示切换分开处理 |
| 通道盒与层编辑器 | [固定上下分区](2026-12-19-channel-layer-split.md)、[短面板](2026-12-20-dockheight.md)、[行操作](2026-12-20-channelops.md)、[关键帧](2026-12-20-channel-key-editor.md)、[层](2026-12-20-layer-actions.md) | 上下常驻，分开滚动。数值默认批量，Alt 单击仅活动项。属性值、路径、关键帧分别处理。显示层沿用多集合，成员关系可影响渲染 |
| 底部信息和搜索 | [反馈](2026-12-20-main-feedback.md)、[历史](2026-12-20-command-history.md)、[窄窗口](2026-12-20-command-compact.md) | 底部查命令，控制台运行 Python，帮助菜单搜索 API。工具反馈不能遮住标题栏 |

## 按键与建模

| 工作流 | 首先查看 | 继续保留 |
| --- | --- | --- |
| Q/W/E/R 更换工具、菜单和输入 | [工具交接](2026-12-19-placement-handoff.md)、[工具菜单](2026-12-20-tool-menus.md)、[持轴](2026-12-20-toolflow.md)、[键位定位](2026-12-20-hotkey-ui.md) | 需要收尾的工具先确认有效编辑再交接。普通输入、松手、取消与用户改键均有独立含义。保留子级继续禁用 |
| 空格和右键路径 | [交互约定](2026-09-14-hotbox-reference-contract.md)、[斜向运动](2026-12-20-marking-input.md)、[快速划选](2026-12-20-hotboxflow.md)、[重排保护](2026-12-20-hotboxenabled.md) | 空格主热盒、工具方向环、对象与组件上下文分别限定范围，不能从停留、返回中心或禁用项推断执行 |
| 多切割和复制 | [细分](2026-12-20-cut-edge-divisions.md)、[撤点](2026-12-20-cut-step-back.md)、[循环重启](2026-12-20-cut-restart-loop.md)、[平面切割](2026-12-20-cut-restart-slice.md) | Ctrl+D 复制切前完整物体，继续多切割，Q 只提交原件，合并撤销。组件原位复制保留菜单入口 |
| 创建多边形与基础体 | [调整角点](2026-12-20-polygonhandle.md)、[退回落点](2026-12-20-polygonundo.md)、[手势](2026-12-20-primitive-gestures.md)、[吸附](2026-12-20-creation-snap.md) | 不足最低点数时不生成退化物体。保持吸附、工具交接与一次撤销 |
| 视图和对象层级 | [物体导航](2026-12-19-object-walk.md)、[按镜头过滤](2026-12-20-shortcutlayers.md)、[视图筛选](2026-12-20-role-visibility.md)、[镜头标记](2026-12-20-cameralinks.md) | 方向键走层级，逗号及句号跳键，Alt 配合逐帧。只看某个视图与修改工程镜头需明确区分 |

## 共用源文件

[接手指南](2026-12-20-workflow-guide.md)列出各入口。新增目录操作先找 [menubar_actions.py](../../scripts/modules/axismeld/menubar_actions.py)、[modeling_registry.py](../../scripts/modules/axismeld/modeling_registry.py) 或 [tool_actions.py](../../scripts/modules/axismeld/tool_actions.py)。布局只传递来源，业务模块负责可用性和写入，普通入口及热盒松手最终使用同一条命令。改动菜单时同步原生许可表和中英文，不复制专业模块的实现。

涉及 [interface_handlers.cc](../../source/blender/editors/interface/interface_handlers.cc)、[wm_event_system.cc](../../source/blender/windowmanager/intern/wm_event_system.cc)、[editmesh_knife.cc](../../source/blender/editors/mesh/editmesh_knife.cc) 和[视图可见性过滤](../../source/blender/blenkernel/intern/layer.cc)的功能依赖新宿主。只复制 Python 脚本到旧安装无法获得对应行为。

## 另行安排

- UV 专项由独立开发线维护。三维视窗接缝默认显隐与存盘时清理接缝是两条逻辑。Maya 布局保存会清除带 UV 的可写本地网格接缝，包含隐藏和共享网格，后续用工程副本。
- Maya 和 3ds Max 格式读写、原生往返及 FBX 备用路径保留，统一放在最后处理。
- [整包长测](../compatibility/2026-12-18-deferred-package.md)与[构建交付](../BUILD_AND_DELIVERY.md)独立安排。图形宿主串行，保留驱动事件与中断记录，不主动复现系统蓝屏。发布前区分历史程序、当前源码与已经过验收的候选包。

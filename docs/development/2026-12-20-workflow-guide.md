# 主界面与建模交互接手指南

先看[操作与实现索引](2026-12-20-interaction-map.md)与[当前问题](../CURRENT_ISSUES.md)，按下表找到自己负责的入口。默认开发线为 `axismeld/phase-2a`。历史交互预览、后续源码与生产验收分别记录。

| 基线 | 可据此判断什么 | 不能据此判断什么 |
| --- | --- | --- |
| 交互预览 R17，716f11ef5c2 | 对应当时的程序和[历史记录](../compatibility/2026-12-19-interactions.md) | 后续修改是否已装入这个程序 |
| R18，9514d0a3f35 | 修正参数格目录、返回中心、层列表、反馈和倒角保护。已有的一次编译结束 | 修复后的菜单是否可用，窗口是否正常 |
| R19 至 R862 的功能开发 | [更改日志](../CHANGELOG.md)与[按条目记录的待验场景](2026-12-19-interaction-worklist.md) | 未经实际操作的独有分支是否可用 |
| R863 至 R900 的逐项验证和修复 | [交互预览实测记录](../compatibility/2026-12-20-interaction-preview.md)，含五项云服务删除、旧架兼容、工具连续切换及窗口退出 | 所有客户场景、跨屏与整包长测 |
| R901 至 R908 | [搜索与面板](../compatibility/2026-12-20-interaction-preview.md)覆盖回车的实际目标、中文搜索、停靠和大纲反查。沿用 MS-01、RET-18 | 跨显示器拖放、所有插件注入的自定义命令 |
| R909 至 R917 | [分离菜单及编辑历史](../compatibility/2026-12-20-interaction-preview.md)，含活动视图搜索、选项标题、热盒参数格、撤销和放开空格后的菜单状态 | 早期版本的通过记录不能直接当作 R917 运行结果 |

[交互接手索引](2026-12-20-interaction-index.md)按操作入口覆盖浮窗、菜单、快捷键、工具手柄、软选择、多网格走选、通道盒与属性编辑器。新增右侧面板功能先读[属性菜单行](2026-12-20-attribute-menu-line.md)，再区分页签跟随、临时查看和固定对象。

## 按工作入口拆分

下表的 Python 模块位于 [axismeld](../../scripts/modules/axismeld) 或 [bl_ui](../../scripts/startup/bl_ui)。原生文件位于 [editors](../../source/blender/editors) 和 [windowmanager](../../source/blender/windowmanager)。相同菜单命令、调用参数与执行回调尽量只有一份。

| 用户看到的位置 | 先读的源文件 | 需要保留的交互 |
| --- | --- | --- |
| 顶栏、F2 到 F6、状态行、工作区 | space_axismeld_layout.py、space_axismeld_menubar.py、space_axismeld_masks.py、space_axismeld_workspaces.py | 菜单集只切换菜单，工作区管理另走[独立交换](2026-12-19-workspace-exchange.md)。保留原生界面开关 |
| 工具架、左工具箱、原生插件 | space_axismeld_shelf.py、shelf_config.py、menubar_runtime.py | [原槽编辑](2026-12-20-shelf-edit.md)、[拖放组织](2026-12-20-shelf-organize.md)、[来源视窗](2026-12-20-multiview-handoff.md)、原生显式按钮 |
| 右侧竖签、通道盒与层编辑器 | space_axismeld_dock.py、space_axismeld_channel_controls.py、space_axismeld_layer_bar.py、space_axismeld_track_bar.py | [上下两区](2026-12-19-channel-layer-split.md)不折叠，滚动独立。无选择时下区照用。直接输入改未锁定选中项，Alt 仅活动项。显示层用真实集合，可多归属 |
| 快捷键、标记菜单与空格热盒 | keymap.py、interaction_keys.py、tool_hotbox.py、maya_menu_catalog.py、view3d_axismeld_hotbox*.cc、wm_event_system.cc | [工具交接](2026-12-19-placement-handoff.md)、[五区悬停](2026-12-20-zone-flow.md)、活动目标及松手身份。方向键走物体层级，逗号和句号跳关键帧，Alt 配对逐帧 |
| 建模与创建 | modeling_common.py、modeling_mesh.py、modeling_adapter.py、primitive_workflow.py、nurbs_primitives.py、view3d_placement.cc、editmesh_knife.cc | [形状与拖动次数](2026-12-20-primitive-gestures.md)、[单击](2026-12-20-click-placement.md)、[X/V/C](2026-12-20-creation-snap.md)。多切割中 Ctrl+D 复制切前物体，Q 只切原件。组件原位复制留在编辑网格菜单 |

## 一次修改的边界

1. 先读对应设计和当前实现。主行、参数格、拖入的旧槽和热盒可能有不同 ID。找准源行后复用 Blender 操作器，能力不同就写清对象、作用域与不可用原因。
2. 业务模块可并行改。共用目录、全局键图、翻译、原生许可表由集成人统一合并。检查分支差异时保护他人的未提交工作。专业模块所有权见[分工](2026-12-15-team-modules.md)。
3. 改动 M3 命令或遮罩时使用 `tools/axismeld/generate_modeling_allowlist.py` 生成原生目录。修改五区或工作流行时用 `tools/axismeld/generate_workflow_hotbox.py`。生成输出是产品源文件，不能充当测试结果。
4. 在[待验场景](2026-12-19-interaction-worklist.md)复用原编号，写受影响入口与边界，不按提交数重复同一操作。灰项清单是历史线索，当前状态以当前源码及对应宿主为准。
5. 已完成入口按[实测记录](../compatibility/2026-12-20-interaction-preview.md)去重。共享入口一次覆盖，状态差异和独有分支单列。打包、驱动风险、长时间使用见[整包清单](../compatibility/2026-12-18-deferred-package.md)。在同一台机器上串行安排图形宿主。

## 仍然分开的工作

- 接缝显示与存盘是两件事。沿用[三维视图的接缝显示规则](2026-12-19-uv-seam-visibility.md)。Maya 布局保存会清除有 UV 的可写本地网格接缝，包括隐藏和共享网格。后续验收使用工程副本。UV 专项由独立开发线维护。
- Maya、3ds Max 和 FBX 既有入口保留，原生往返与外部宿主放到最后。不要把插件加载成功当作工程往返无损。
- “保留子级”保留灰项。关于跨编辑模式修改物体的限制见[全局软选择](2026-12-19-soft-global.md)。近似能力不能重复挂到不同的命令上。

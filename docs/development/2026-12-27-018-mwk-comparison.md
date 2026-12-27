# Maya Workflow Kit 0.35.0 与 AxisMeld 的取舍

2026-12-27。问题是用户同一个意图，从不同入口发起时会不会得到同一个结果。对照已发布的 AxisMeld 0.1.17、0.1.18 候选代码和 [MWK 0.35.0 发布包](https://github.com/5hyuns/maya-workflow-kit-for-blender/releases/tag/v0.35.0)。[旧路线](2026-12-26-mwk-port-plan.md)基于 0.34.0，保留当时结论。本次没有覆盖本机 0.22.0 的试用配置。

**最值得吸收的是共用命令、选项和撤销边界。** 同一个“复制面”，用户从选项框切换过“分离”，再点工具架时不应该得到另一个结果。用同一个命令标识解析本次参数，工具架和热盒只决定怎样触发。这个规则也适用于 UV 的选择域。

## 五项本轮落点

| 观察 | 0.1.17 的差距 | 0.1.18 的具体行为与边界 |
| --- | --- | --- |
| [命令选项](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/option_windows.py) 和 [复制面](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/duplicate_face.py) | 选项格与正文分开，直接调用不能复用上次选择 | [复制面、提取面](2026-12-27-018-face-output.md)分开记忆。可执行、仅保存或重置。在本次进程中有效，保留默认命令和 Ctrl+D。受保护数据不强行处理。 |
| [补面候选](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/quad_draw_fill.py) | 一条边配散点的候选容易漏掉较长的对边 | [Quad Draw](2026-12-27-018-quad.md)支持两条开放边或边加散点。Shift 看预览，四边形绿色、三角形紫色。可见投影相交或松开前候选变化时不落面。未做通用三维自交求解。 |
| [UV 组件](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/uv_components.py) 和 [组件邻接](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/component.py) | 部分增长和收缩绕到原生命令，沿循环有时切换到边 | [选择规则](2026-12-27-018-uv-selection.md)共用可见 UV 的拓扑和当前模式。保留 Blender 的同步、独立选择和粘连选项，保留原生菜单。 |
| [UV 视图](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/ui/uv_display.py#L885) | 物体模式或空选时视图可能停在默认图块，编辑时聚焦没有扣除侧栏 | [A、F](../../scripts/modules/axismeld/uv_editor/navigation.py)只移动视图，选中组件优先，空选取全部可见 UV。单点保持缩放。工具栏和侧栏占用部分不计入可见区域。 |
| [平面投影](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/uv_projection.py#L393) | 平面投影只能独立拉伸宽高，保持比例属于另一条法线投影命令 | [投影计算](../../scripts/modules/axismeld/uv_editor/projection.py)复用已有中心等比缩放。3D 和 UV 编辑器的平面选项共用。默认不启用，保留法线投影的独立开关。以物体局部坐标为准，不模拟完整 Maya 投影节点。 |

## 可复核的对比

参考包标签解析到 8d324d7f81f6e036e3f95cdf3ced31047fa15ec1，下载包 SHA-256 为 `e9c8d8daa22752e206eb0ed30e52dde548c49fe44ae43c81cedb3cf0aea6d6ff`，与发布方散列一致。MWK 在隔离 Blender 5.3.0 启用。AxisMeld 的开发回放在 0.1.17 二进制的独立副本中加载变更脚本。均使用窗口注入事件，未操作用户的工作场景。本轮没有启动 Maya 做逐像素或实体鼠标对比。

两块可见 UV 的边界分别为 (2, −1) 至 (3, 0) 以及 (6, 2) 至 (8, 3)。每次按键前还原图像视图。0.1.18 额外加入隐藏面、第二 UV 层及共享网格，检查它们不会改变可见范围。下表为工作画布中心 UV，保留两位小数。MWK 按整个窗口区域计算，AxisMeld 扣除覆盖控件，布局和缩放余量不同。

| 操作 | MWK 0.35.0 | 0.1.17 | 0.1.18 开发回放 |
| --- | --- | --- | --- |
| 物体模式 F | (5.00, 1.00) | (0.33, 0.49) | (5.00, 1.00) |
| 物体模式 A | (5.00, 1.00) | (-0.04, 0.45) | (5.00, 1.00) |
| 左侧面已选 F | (2.50, -0.50) | (2.27, -0.52) | (2.50, -0.50) |
| 左侧面已选 A | (5.00, 1.00) | (5.00, 1.00) | (5.00, 1.00) |
| 编辑模式空选 F | (5.00, 1.00) | (0.33, 0.49) | (5.00, 1.00) |

- 关键判断是目标能否进入画面和落在可用区域中心。0.1.17 在编辑模式按 A 已经能看全。在物体模式与空选时，边界远离默认图块，0.1.17 的画面未覆盖目标。MWK 初次启动出现 Quick Setup，首次输入记录作废。关闭启动弹窗后才采集上表。
- 4×1 长条的平面投影，关闭保持比例时 U、V 都是 0 至 1。开启后 U 仍是 0 至 1，V 为 0.375 至 0.625。参考侧运行发布包中的投影数学函数，AxisMeld 侧执行实际操作器。未比较交互式投影手柄。
- 测试脚本最初在 Python 中模拟工具架，外层省略撤销参数，随后执行撤销发生一次访问异常。堆栈位于场景集合的撤销回读。按与 UI 一致的外层撤销参数执行后通过。脚本作者应在有界面且需要独立撤销步时显式调用 `bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command='mesh.duplicate_faces')`。不宣称已排除第三方脚本故意抑制撤销的风险。不要将所有包装器都增加一个撤销步。
- 复核入口为[视图事件](../../tests/python/axismeld_018_uv_frame.py)、[平面投影](../../tests/python/axismeld_018_uv_planar.py)、[选择](../../tests/python/axismeld_018_uv_selection.py)、[建模分派](../../tests/python/axismeld_018_face_output.py)和[补面](../../tests/python/axismeld_018_quad_events.py)。

## 后续优先级

下表为代码审读和设计建议，未计为本轮完成项。

| 顺序 | 学什么 | 在 AxisMeld 里落到哪里 | 最小可验收结果 |
| --- | --- | --- | --- |
| 1 | [选项复用](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/option_windows.py)和[命令撤销](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/undo_steps.py) | 沿用 [modeling_adapter](../../scripts/modules/axismeld/modeling_adapter.py) 和 [maya_options](../../scripts/modules/axismeld/maya_options.py)。先审计连接、合并、挤出。只记数值和显式开关，活动物体、来源视图和选区每次重新解析。 | 同一次选区分别从正文、选项、快捷键、工具架和热盒发起，比较对象数、拓扑、UV、活动项及单步撤销。取消或来源失效不写状态。 |
| 2 | [快捷键行与冲突查找](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/keymap/hotkey_rows.py) | 结合已有[搜索](../../scripts/modules/axismeld/hotkey_search.py)及[占用检查](../../scripts/modules/axismeld/hotkey_occupancy.py)，给出当前编辑器、模式、模态工具与插件绑定的来源。 | 查 F 或 X 时能看到哪个入口先接收、为什么当前无效、如何恢复个人设置。保留不同编辑器同键不同义。 |
| 3 | [个人设置收集和校验](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/settings_io.py#L225) | 在现有[工作区](../../scripts/modules/axismeld/workspace_exchange.py)、[热盒](../../scripts/modules/axismeld/marking_exchange.py)与[工具架](../../scripts/modules/axismeld/shelf_config.py)外加一个可选导入清单。沿用各模块验证，不写场景和插件开关。 | 导入前能预览缺失命令和冲突，分项恢复，失败回滚。跨机迁移不带脚本、凭据和绝对路径。 |
| 4 | [只读输入与重放](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/model_history.py) | [现有两步历史](../../scripts/modules/axismeld/construction_history.py)先补输入指纹及影响范围提示，再按工具扩展。投影可先做一次性预览。 | 源网格变化时拒绝覆盖，取消后双 UV、形态键和组件选择集不变。不要默认常驻复制大型网格。 |
| 5 | [依赖图过滤](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/depsgraph_filter.py)和[窗口引用](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/live_refs.py) | 热盒只在结构或选区确实变化时失效。保留原生窗口、RNA 以及 Blender 插件的上下文。 | 先量首次唤出与连续唤出的耗时，确认有瓶颈再缓存。撤销、关闭窗口、切换编辑器后不能执行旧目标。 |

原清单的 MWK-16 至 MWK-23 仍独立跟踪。绑定、动画和游戏导出没有混入这次建模与 UV 交付。

## 保留自己的方案

- [扩展清单](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/blender_manifest.toml)的版本上限为 5.4.0，不含 5.4。AxisMeld 使用 Blender 5.4 Alpha 内核。整包嵌入会同时带来另一套键位、界面、启动流程及配置所有权。没有在程序中打入 MWK 的脚本、预设、图片或启动文件。
- [MWK 的命令兼容层](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/command_line/cmds_poly.py)可用于查语义。暂不声称支持完整 MEL、maya.cmds、场景节点历史或任意脚本往返。
- 参考 [Maya UV 快捷键](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-0AFB7E06-7F51-4D4D-A3DD-E0221CDF73AB)、[选择域](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-DB08A540-8F7B-4B1E-8192-D346C176833C.htm)、[平面映射](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-E2066AB5-E95E-4276-A1EA-7E6536FD8630)和[补孔](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-F08FBA46-4E34-418E-8556-0BB741898D1D.htm)。MWK 发布说明也列出了倒角、多边形三角化、某些 UV 及操纵器行为的差异。它是对照来源之一，不能代替 Maya 验收。

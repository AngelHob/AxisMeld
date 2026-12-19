# 选择遮罩与 Q/W/E/R 中的 Asset Centric

R38 后续处理见[点选最近资产物体](2026-12-19-asset-pick.md)。下方保留早期分析。

当时结论：保留 tool_hotbox.py 中 select.container 的待支持状态。当前无独立可切换的资产拾取语义，状态行不加重复入口。不改场景、映射和拾取实现。

## Maya 2026

本机 scripts/others/commonSelectOptionsPopup.mel 11、55–58 与 scripts/startup/defaultRunTimeCommands.mel 2203–2207 共用 selectPref -containerCentricSelection，createPreferencesOptVars.mel 746 默认为关。
[Autodesk 选择资产](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-A7BA2418-A28B-4BED-B07E-D1F1D4420F88) 与[发布节点与属性](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-93823D5C-2DFE-476C-B624-B77D862AC3EA) 区分了有自身变换的容器与高级资产。Q 可把蒙皮拾取转给同资产另一支的骨架。变换工具按操作寻找最近发布相应属性的节点，同一命中在 W 下可以选中间层，E/R 下可以选更高层。

## 对应边界

- source/blender/depsgraph/intern/depsgraph_query_iter.cc 505、draw/intern/draw_context.cc 866 表明实例与实例化物体共用 select_id。普通集合实例已有整体拾取，关掉一个新选项也无法还原对实例内部元素的单独命中。
- source/blender/editors/space_view3d/view3d_select.cc 2684 的 axismeld_pick_root_base 沿 parent 走到可选根。现有根拾取保留，不能越过父链选到不同支的已发布节点。object_select.cc 812 的集合成员选取仍是批量选择。
- scripts/modules/axismeld/modeling_common_ops.py 463 只检查 obj.asset_data，资源标记没有指定成员到控制器的分派。Ctrl+G、锁定属性、集合名与链接层级也无法证明这一关系。
- GitHub [SmartScene Toolkit](https://github.com/ytianle/SmartScene_Toolkit-Jun2025) 公开的 Powerful Select 提供父项拾取，未给出资产发布或按工具解析机制。没有引入外部依赖。

若后续确需支持，先明确用户是否需要显式的容器成员、选择变换及分工具通道映射，并规定嵌套、隐藏、链接与多归属策略。此轮不新增数据模型。后续判据应至少区分同一网格在 Q/W/E/R 的不同目标以及普通集合实例原有行为。未运行验证。

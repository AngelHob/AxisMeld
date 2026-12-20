# 当前视图层的物体运动路径与约束清理

保留 Edit → Delete by Type 原有选中入口。Delete All by Type 的两行单独打开清单，只列本视图层有对应物体数据的候选。命令在 Maya 3D 物体模式、开启全局撤销、非播放、非隔离时可用。清理对象无须先被选中。分页列出全部可处理与跳过对象的名称、路径帧段或约束数量，以及跳过的具体原因。没有可清项目时只提供信息。确认框默认未勾。

## 原生作用域

object_edit.cc 的 motion_paths_clear 仅在 only_selected 为真时取 selected_editable_objects，默认值会遍历 editable_objects。object_constraint.cc 的 object_constraints_clear_exec 同样只读取 selected_editable_objects，只清物体约束。context.cc 的 CTX_data_selected_editable_objects 读取同名上下文集合。沿用 edit_by_type_ui.py 的 temp_override，一次传入完整目标列表，只为 screen_ops.cc 的 poll 临时覆盖 object 和 active_object，执行前比对实际读回列表。原物体选择、活动项、骨骼路径、骨约束和父级不写入。只调用一次原生 EXEC_DEFAULT 并关闭嵌套撤销，外层 INTERNAL + UNDO 负责一步撤销。若已发生写入后报错，明确报告并保留这一步。

## 审核与时序

- 命令可用性只读当前上下文与候选存在性。target 仅返回会话身份和候选的纯值。弹窗及确认分别重取当前场景、视图层、视区、工作区、对象、动作和数据身份，检查清单与资格。关闭或换源即取消。
- 排除隐藏、不可选、锁定、链接、覆盖、资产、实例共享、其它场景共用及驱动对象。批量收集其它场景和实例的成员，避免对每个对象逐场景查询。物体路径允许普通动作，保留动作与关键帧。约束额外排除动画/NLA、刚体及引用风险，包括其它对象依赖和数据块驱动读取。保守排除不能确定独立的对象。无约束烘焙，位置和姿态可能变化。
- 以最近一次呈现清单为准。弹窗不持有 RNA，按源窗口令牌恢复上下文。预览仅在打开时形成，确认时重算一次。原生路径只释放物体的路径缓存，不重算轨迹或写入动画。

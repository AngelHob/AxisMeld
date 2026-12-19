# 变形 → 绘制修改器遮罩权重

Maya 2026 的 startup/ChaDeformationsMenu.mel 和 startup/defaultRunTimeCommands.mel 调用 PaintSetMembershipTool 及其 Options。others/artSetPaintSelectSet.mel 选择待修改的集合，artSetPaintOptionsPopup.mel 提供添加、转移、移除。Blender 权重控制修改器的连续影响程度，零权重不等于移出集合。因此原行改名，弹窗明示只进入权重绘制，不转换二元成员或修改集合。选项格还打开原工具设置。

此前 Paint Weights 按类别只接受单修改器。新入口从单一网格的 1 至 32 项已知变形栈中选择修改器及其独占的已有顶点组，不能凭活动组猜测。沿用 deformer_paint 的目标、绑定和单组保护，拒绝未支持类型、形态键、骨架、父级、共享网格、隐藏几何及危险画笔选项。未启用、控制物不适用、固定索引挂钩、锁定组、同栈共用组均不作为候选。展示反相标记，说明其它组引用者（例如材质）仍会读取真实笔触。

在菜单阶段只读轻量条件，弹窗和确认时检查原视窗、单场景、网格拓扑、修改器顺序与身份、引用和活动组。popup_choices 保管临时选项，确认前不切模式。复用 paint_reduce_weights._enter 的原生权重绘制、失败恢复和 paint_return 会话，不替换工具或画笔，不自动落笔、建组、清权重或改修改器。成功后所选组成为活动组，返回物体模式沿用现有快捷键。保留原单修改器和形态键工作流。

待手验：同栈两组选择非活动反相项，取消和修改器换序后确认，锁定或共用组，工具设置及 Q/W/E/R 返回，确认首次落笔前权重和绑定不变。

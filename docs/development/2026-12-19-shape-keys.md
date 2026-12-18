# 交换两个形态键的目标几何

Maya 2026 的 startup/defaultRunTimeCommands.mel 第 14534 行经 performBlendShapeSwap 进入 others/doBlendShape.mel 的 swapBlendShapeTargets。它确认共同的变形器，交换目标输入，并可交换两条权重别名。Blender 形态键存储同一网格的局部坐标。object.shape_key_move 会移动键序，不能替代。只接“交换形态键目标几何…”，原有形态键创建、镜像、删除和编辑器保留。

对象模式单选活动、本地可编辑、单用户网格。以活动非基准键为第一目标，选择第二个。两者需为直接相对 Basis 的叶键，未被其他键引用、未锁定、顶点组相同且有效、点数完整。支持权重关键帧和权重驱动，拒绝含直接点位动画、NLA 或无法确认路径的键数据。权重、名称、别名、顺序、相对关系、顶点组和动画路径不变化。权重通道作用的新形状会不同，确认框明确说明。不会改原网格顶点、外部目标对象或其他键。

仅用 rna_key.cc 的 ShapeKey.points 批量坐标访问。弹窗保留来源和键身份，在选定目标时记录两组坐标摘要，提交时重新检查。先完整读取两组坐标，拒绝无效和相同数据。写失败回滚，原生单步撤销，不提供重放。

第 1346 行 BakeTopologyToTargets 调用 bakePartialHistory -ppt，第 15184 行 AddTweak 调用 deformableShape -ctw。Blender 没有对应的前后拓扑历史及独立微调节点。[Apply Modifiers with Shape Keys](https://github.com/CGCookie/apply_modifiers_with_shape_keys/) 和 [BlenderShapeKeyTools](https://github.com/TiberiumFusion/BlenderShapeKeyTools) 提供修改器应用等工作流，未找到能将任意拓扑历史映射回全部目标又保证原键、引用和动画身份的轻量接口。两项保灰，不引入外部代码。

待验不同权重下几何交换、同顶点组、权重驱动、相对键链、锁定与共享、对话框期间更改活动键或点位、取消、单次撤销和保存重开。未编译或运行验证。

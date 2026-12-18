# 多边形组件筛选（单次）

本机 Maya 2026 defaultRunTimeCommands.mel 的 PolygonSelectionConstraints 打开 openSelectionConstraintWindow，polySelConstraintPanel.mel 包装专用约束编辑器。这里仅对确认时的编辑网格执行一次筛选，不注册持续拾取约束。原 selection.non_manifold 保留 Blender 独立入口，移交其 PolygonSelectionConstraints 别名。

仅一个可见、可编辑、单用户本地网格和单一面或边模式。面按三角、四边、五边以上或面积，边按实际网格边界、松散、锐边标记或长度。面积和长度是未求值网格的本地单位，阈值含端点；锐边读取标记，不按二面角推断。按当前选择求交、替换、添加、减选，求交或替换无匹配会清空范围内选择。保留范围外同域选择。可见指未隐藏并在当前独显面闭包内，包含背面及遮挡部分。

editmesh_select.cc 的 select_face_by_sides 在替换前清除全网格选择，无法直接用于独显。沿用相同面边数判断、BMesh 的 calc_area、calc_length、is_boundary、is_wire 和 smooth。打开弹窗及提交时校验来源和真实独显面范围。局部视图必须有有效组件掩码，普通物体局部视图不执行。使用面遍历位置，不信任 Python 可写元素索引。独显边仅取范围内面的边，松散边不属于面闭包。

只在确认时生成变化计划；不改选择模式或隐藏标志。原生 BMesh.select_flush_mode 默认向上同步并移除失选历史。按 bmesh_marking.cc 的边到面规则预查，若冲刷会改变任一隐藏或范围外面的选择则整步拒绝。共享边、点属于可见闭包，保留未动邻面的原生关联。无变化不入撤销，变更走单个 UNDO 操作器。

待验四种集合操作、无匹配、负缩放下本地测量、隐藏及范围外已选、共边冲突、独显失效、双视窗、撤销和重做。按要求暂不运行。

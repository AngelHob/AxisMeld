# 转换标记菜单的连续边、循环步进与筛选

Maya 2026 的 scripts/others/polyConvertMM.mel 第 66、102、268、317 行提供连续边及选项、沿循环收缩和扩大、选择约束。performSelContiguousEdges.mel 传递切平面和空间转角以及可选距离。AxisMeld 已有同组原生操作和独立单次条件筛选，Ctrl 右键转换菜单仍保留这几处灰项。保持原方位和节点 ID，仅对齐现有命令。

- 连续边和循环步进沿用 mesh.axismeld_contiguous_edges 及 mesh.axismeld_loop_step。原生 poll 排除有效组件独显，执行时检查单网格、隐藏和开放链条件。保留原选择模式和已有快捷键。
- 新增 selection.contiguous_edges.options 对应 SelectContiguousEdgesOptions。常用菜单及热盒以完整行身份匹配；转换环沿用已有选项格。只读当前网格源和选中链，确认前重新核对。执行一次原生选择，切平面角与局部空间角均为 0–180 度，每端边数 0 表示不限。不改原主行参数，不保存 Maya 选项，不重复历史。
- 列表“多边形组件筛选（单次）”直接调用 select.polygon_filter，沿用其独显保护与可见域规则。顶点面、复合删除、环线复制和其他不相同的操作继续灰。选择边界 PolySelectTraverse 3 按当前域返回，不能直接拿切到边域的 region_to_loop 替代。

仅在 AXM_context_modeling.hh 明列新增五条行和命令配对，不开放通配。统一生成阶段需更新建模命令许可和选项统计。待验主菜单、热盒和转换环格位、Ctrl 释放、选项取消和确认、撤销、隐藏和独显、短链和多物体拒绝。按要求未执行验证。

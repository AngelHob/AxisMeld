# Ctrl + 右键的边界拾取与选区边界

本机 Maya 2026 的 scripts/others/polyConvertMM.mel 将这两行放在 To Shell Border 后面。startup/defaultRunTimeCommands.mel 中 SelectBorderEdgeTool 设置 polySelectContext 的 mode 2 并启用该工具。SelectPolygonSelectionBoundary 调用 PolySelectTraverse 3，others/PolySelectTraverse.mel 按当前元素类型调用 polySelectConstraint -pp 3。

- context.convert_menu.border_tool 直接复用 selection.constraint_border。单网格边模式、未独显时选择当前视区的边界拾取约束，后续点击开放边界才选相连边。保留已选的指示、内边点击保护和既有约束 Off。不改变工具、自动切域或立刻执行 To Shell Border。
- context.convert_menu.boundary 调用 selection.component_boundary。仅单网格、单选择域、无独显且网格全部可见时取选区内圈。参照 Blender bmo_region_extend_contract 的非跨面步进邻接，点沿边、边按公共端点、面按公共边。仅保留有未选同域邻居的已选项。开放网格外侧没有实际邻居，不自动充当未选面。原有 To Edge Perimeter 仍将区域转为边。
- 采用 BMesh 只读邻接预判，避免在无结果时触发 region_extend 的选择刷新。仅有实际缩减时写选区并执行原生双向选择刷新和历史校正，一步撤销。无选区、全壳无边界、全部已在边界、存在隐藏元素均原样返回。菜单绘制只查上下文、选择域与计数。复用既有转换操作器并在末尾追加枚举，保留原值。

待集中手验：边模式启用工具后分别点内边和开放边，再从选择约束关闭。较大网格中选内部 3×3 面只去掉中心面，撤销恢复。点域内部九点和线性连续三边按实际邻接处理。全壳无边界、混合域、隐藏和独显时不改选择。

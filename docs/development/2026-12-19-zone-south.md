# 热盒南区编辑器

Maya 2026 startup/HotboxSouthMenu.mel 的 switchPanelToType 发现脱离面板时返回，否则替换当前焦点面板。按原八向排列。复用 AxisMeld Panels 的来源与历史保护，恢复时走原生返回本面板的 3D 视图。不聚焦其他分区，不覆盖其他工作区，也不额外创建窗口。范围限定主窗口 Maya 视区。

|方向|Maya|实际入口|
|---|---|---|
|N|Outliner|panel.outliner|
|E|Graph Editor|panel.graph_editor，保护驱动器页|
|SE|Dope Sheet|panel.dope_sheet，保护时间线、动作和形态键页|
|S|Hypergraph|无等义 DAG 图，保灰|
|SW|Node Editor|panel.node_editor，几何节点或合成器选择器|
|W|Hypershade|panel.hypershade，活动材质的着色器|
|NW|Render View|panel.render_view，仅现有渲染结果|
|NE|Set Editor|sets.editor，复用当前模式的选择集管理弹窗|

所有命令固定映射。编辑器更换沿用 viewport_actions 和 space_axismeld_dock 的布局锁、历史、固定页、松键后来源核对。集合弹窗不改变布局，可在锁定时使用，弹出前复核模式。不重建集合或执行渲染。

待验八向布局、快速释放、已有固定节点和其他摄影表模式、换工作区、布局锁、集合管理返回、原视角恢复及子窗禁用。未运行或编译。

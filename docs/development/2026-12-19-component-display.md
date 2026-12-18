# Display > Animation > Lattice Shape

Maya 2026 defaultRunTimeCommands.mel 5253–5261 分别调用 toggle -latticePoint 和 -latticeShape。[官方 toggle 说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/toggle.html) 把晶格形状与控制点分开。AxisMeld 以当前 Maya 视窗的晶格编辑模式为范围，复用 overlay_lattice.hh 中分开的笼线、点两条绘制路径。切换 display.lattice_shape 只隐藏或恢复当前视窗中的编辑晶格笼线，不影响其他模式的晶格、控制点可见性、键盘编辑、选择、变形、物体过滤或其他视图。选择和深度专用通道保持原状。范围与 Maya 的逐对象设置不同。

原有 display.lattice_points 保留。新增 SpaceView3D.axismeld_lattice_shape，运行时位 26 取负，默认显示，不保存。复用当前设置命令和 Maya 工作区、预设检查，点与线同时关闭时两条恢复命令都可用，即使随后关闭叠加也能先恢复各自设置。未持久化、不进场景撤销。

不接其余五项。initHUDScripts.mel 1189–1196 中 ToggleCompIDs 对应第 4 项，即菜单中的 UVs；已有 display.component_indices 覆盖点、边、面，不更改开发者选项。ToggleHoleFaces 控制 Maya 的 invisibleFaces，不等于普通隐藏。subdivToggle.mel 的前三项切换细分曲面节点的 dispVertices、dispEdges、dispFaces，不能替换成普通网格顶点点标、边线或面选模式。GitHub 检索未见解决这些原生语义差异的轻量实现，不引第三方依赖。

待合并后统一验收双视窗、笼线和点的四种状态、同时关闭后的恢复、退出编辑与切换原生布局。

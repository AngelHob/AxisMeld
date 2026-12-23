# Modeling Toolkit 分组和视窗镜像（#62、#63）

2026-12-23。以 [Maya 按钮参考图](https://raw.githubusercontent.com/AngelHob/AxisMeld/e530f54ebc6f7eb08717bd5ccc4ef5bb0719a213/0.1.4/modeling-toolkit-maya-buttons.png) 及本机 Maya 2026 modelingToolkitPluginInitStrings.mel 第 285–308 行为依据。#63 取代旧版侧栏对称与软选择布局，#62 取代旧版精简按钮顺序。选择深度与约束逻辑独立。

1. Mesh、Components、Tools 三组默认展开，原生可折叠面板，固定等宽双列，行内图标与文字左对齐。Mesh 按 Combine / Separate、Smooth / Boolean 排列。Components 为 Extrude / Bevel、Smart Extrude / Add Divisions、Bridge / 空位。Tools 为 Multi-Cut / Target Weld、Connect / Quad Draw。Crease、Insert Loop 从这里移出，其他入口和激活后的工具设置保留。
2. 复用已注册的 mesh.subdivision_modifier、mesh.boolean_union、mesh.extrude_manifold、mesh.subdivide、tool.mesh_connect。Maya 默认 Boolean 为并集。AxisMeld 采用现有修改器与 Blender 流形挤出，保留差异说明、模式及选择限制，不承诺生成与 Maya 相同的拓扑。顶点域仍使用顶点倒角。组件的参数从该组标题齿轮进入，参数项与正文独立执行，保持源视口校验。禁止用双击正文代替参数入口，避免首击先改变模型。
3. 删除右栏 Soft Selection 和镜像行以及空白。保留原比例编辑、热键、对称设置和约束。Maya 网格编辑视口在顶部工具栏右端复用 Blender 原生镜像图标、X/Y/Z 及自动合并，保持原生对象轴绑定。普通布局和其他模式不变。
4. CPU 验证顺序、图标、分组折叠、参数命令、紧凑标题栏轴开关与原菜单入口。实窗另核按钮间距、折叠、点击和窄栏文字截断，不以静态测试替代人工验收。

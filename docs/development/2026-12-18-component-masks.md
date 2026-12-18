# 选择菜单的网格组件类型

本机 Maya 2026 的 defaultRunTimeCommands.mel 第 20268–20305 行将 SelectVertexMask、SelectEdgeMask、SelectFacetMask 作为切入组件并且限制选择域的操作。它们与下方把已有选区转换为点、边、面的命令不同。AxisMeld 已有 F9、F10、F11 和组件标记菜单，使用 adapter.COMPONENTS 调用 object.mode_set 和 mesh.select_mode。

主菜单和热盒的“选择 → 组件”复用这三个入口和已有上下文检查。重复选择同一类型不来回退出编辑，不额外写选择状态。多组件模式保留原命令，顶点面角与 UV 不改。Maya 的隐藏操纵器在本版沿用既有 F9 到 F11 工具显示规则，避免切换时修改用户全局开关。

switch08 通过主菜单指令进入顶点，再从热盒进入边、面模式。核对了三个可用行和唯一活动域，重复选择面仍留在编辑态，选摄影机时拒绝切换。

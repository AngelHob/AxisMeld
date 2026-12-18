# 连接工具

Maya 2026 defaultRunTimeCommands.mel 的 EnterConnectTool 进入 dR_connectTool。物体和点边面右键选项均另开 toolPropertyWindow。ConnectComponents 是独立的一次性动作。这里保留原命令，用 builtin.axismeld_connect 进入持续选择工具，菜单层处理物体转编辑和打开工具页。

- 仅在 EDIT_MESH 注册。直接使用 Select Box 的工具键图，保持 Maya 空白点击、框选、修饰键与个人改键。工具页复用原生选择域和框选模式，边域可调等分切线数。原有预高亮开启时同样支持此工具。不接管手柄、快捷键、导航、按键确认或其他工具。工具切换不提交。
- 只点“连接”才执行。执行时重新检查对应视区、当前工具、编辑对象与数据身份及选择域，使用点击时的实时选择。点限两枚未相连的连通顶点，走 mesh.vert_connect_path。边单刀或面带走已有 mesh.axismeld_connect_components，沿用中点、连续对边和无分叉限制。多刀仅限边模式，复用 axismeld.connect_edges 并额外检查端点、朝向、凸性与数量。条带外共边随之插点。
- 只处理完整可见、无形态键和编辑镜像的单个本地独占网格，不在局部视图或独显中执行。混合模式、隐藏组件或无效路径拒绝。只在执行时检查网格，不在绘制时遍历拓扑。每次提交单独撤销，完成后仍可继续选择。未提供 Maya 滑移、边流和交互预览。

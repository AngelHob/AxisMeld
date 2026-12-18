# 折痕工具与精确权重

Maya 2026 defaultRunTimeCommands.mel 将 PolyCreaseTool 激活为 polyCreaseContext，PolyCreaseToolOptions 同时打开工具属性。点、边、物体三个 Shift 右键均有两项。Blender transform.vert_crease 和 transform.edge_crease 是原生模态相对调整，现有 mesh.interactive_crease_vertices 与 mesh.interactive_crease_edges 保持原样。现有 crease_sets 负责已存集合，选中组件的绝对值或逐项增减需要独立入口。

在 Edit Mesh 注册 builtin.axismeld_crease。只在激活期间分派无修饰中键拖动，原生决定实时变换的确认与取消，初次启动原生变换可能添加零值数据层。左键保留选择，工具设置提供精确赋值按钮。工具激活本身不创建层、不修改选择或权重。沿用 Target Weld 的兼容界面隐藏保护。物体转编辑、入口身份及工具属性栏由外层处理，物体入口应清空默认全选，已有编辑选择保留。

mesh.interactive_crease_vertices.options 与 mesh.interactive_crease_edges.options 仅操作一个本地单用户编辑网格的纯点或纯边域。确认前对照视区、目标、选择、元素身份、初值和属性类型。拒绝隐藏残选、局部视图及同名冲突。以 0 到 1 的 Blender 权重替换，或逐个加有符号差值并限幅。无变化不建层，写入失败还原，撤销一条。拖动另排除比例编辑以免波及未选部分。无 Maya 历史节点和自动折痕集联动。

待验中键激活与确认、Q 切出、点边域切换、取消、相对越界、无层全零、同名冲突、目标变化、组件选择及撤销。未执行宿主或测试。

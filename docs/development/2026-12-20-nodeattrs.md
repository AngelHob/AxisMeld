# R289 节点编辑器属性显示

Maya 2026 scripts/startup/hotkeySetup.mel 507–509 和 namedCommandSetup.mel 1524–1533 将 1、2、3 绑定到 NodeEditorHideAttributes、NodeEditorShowConnectedAttrs、NodeEditorShowAllAttrs。Blender space_node/node_edit.cc 的 NODE_OT_hide_toggle 与 NODE_OT_hide_socket_toggle 会翻转选区状态，混合选区或重复按键不保证切换到指定显示级别。按相同显示标志使用原生 RNA 定向设置。

- 只读当前节点编辑器的 edit_tree。限可编辑本地 Shader、Geometry、Compositor 树，排除库、覆盖、求值副本及不可编辑宿主。仅处理已选普通节点，跳过框架与重路由。空选不借用活动节点。
- 1 仅折叠节点，保留插口显示组合。2 展开并隐藏未连接的可用输入输出。3 展开并显示这些插口。已连接、禁用及动态扩展占位口保持原样。保留选中节点、预览、参数区、折叠分组、默认值和链接。按 rna_node_socket.cc 的 hide setter，隐藏未连接插口时原生会清除该插口自己的选择标志。
- 这是节点树本身的原生显示状态，共用该树的窗口同步可见。available 和 run 只服务当前上下文，外层操作器负责 Maya 键位、冲突与单次 UNDO。执行先记录实际差异，写入异常尽量回退，无法完全回退时保留撤销机会。无有效选区或重复执行没有新变更时不写。

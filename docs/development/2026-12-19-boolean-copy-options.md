# 四种表面布尔副本的选项

Maya 2026 的 defaultRunTimeCommands.mel 把 Slice、Hole Punch、Cut Out、Split Edges 四个选项映射到 polyPerformBooleanAction 5–8。polyPerformAction.mel 的共用面板包含输入物体显示、新输入操作、交互更新和交线标记。AxisMeld 的四个正文调用原生 mesh.axismeld_split_edges_copy，生成静态独立网格。因此选项明确区分两个输入的角色，只调整结果的显示，不复刻 Maya 历史节点或改写输入物体。

- 保留正文的默认行为。A 是活动物体，B 是另一选中网格。选项可交换被切表面与切割体。交换只改变求解和输出矩阵使用的局部指针，保留原活动物体、选择和集合关系。
- 默认线框。可选择实体显示，结果与原物体重叠时需手动隐藏原件查看。两种方式都禁用结果渲染，不改视区着色。Slice 沿交线分离，Split Edges 保持连接，Hole Punch 和 Cut Out 分别保留外侧和内侧，不封口。
- 共用原生轮询、交线求解、目标集合保护和发布事务。对话框绑定来源视区、视层、活动集合、两端物体和网格身份、变换与拓扑计数。确认时重新取值，变化则取消。取消不建副本，成功由一次撤销移除结果。
- 四个命令使用 mesh.boolean_{slice,hole_punch,cut_out,split_edges}.options，执行 axismeld.boolean_copy_options，分别传 SLICE、HOLE_PUNCH、CUT_OUT、SPLIT。正文和其他重网格副本仍使用旧默认值。

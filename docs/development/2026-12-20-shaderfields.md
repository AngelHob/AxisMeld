# 属性编辑器中的表面着色器

现有属性页保留活动材质槽、材质 ID 与视口显示。新增 draw(layout, context, material) 只接收当前活动物体的活动材质，在独立紧凑列展示场景引擎的实际表面输入。EEVEE 和 Cycles 识别专用材质输出及通用输出。Workbench 等无对应目标时给出范围提示。

Blender properties_material.py 的 panel_node_draw 使用 get_output_node 与 template_node_view。前者通过 ntreeShaderOutputNode 调用 node_tree_set_output，可能在绘制时归一化输出标志；后者递归显示上游并允许改接线。这里按原生优先次序只读选择输出，专用目标优先于 ALL，同类优先已激活项，再回退到首项。仅读取当前材质树，按输入插口建立一次直接连线索引，避免每一行调用会遍历全树的 NodeSocket.links。

表面路径允许有效单线和简单转接，遇到混合、组、静音、环或无效输出不推测内部着色器。Principled BSDF、Emission、Diffuse BSDF、Glass BSDF 只列定义中选定的常用插口，跳过不可用项。连线只标明来源，不画可编辑默认值。未连线标量与颜色直接使用原生 RNA default_value 控件，遵循原生动画及编辑规则。链接、覆盖、求值或只读数据不允许编辑，显示只读提示。提示共享材质的数据用户数，使用共享几何数据槽时另作提示，不遍历工程找使用者。

使用现有中英文切换和侧栏宽度，短标签与长来源分开布局，限制行数，不在 draw 中创建数据、切换活动节点或改动连接。

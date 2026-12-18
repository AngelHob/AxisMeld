# 网格显示 · 设置顶点法线

命令 normals.set_vector，操作器 axismeld.set_vertex_normal。按 modeling_mesh.py 同类 _edit 注册，category='Mesh Display'、section=('Normals',)、requires='vertices'、invoke=True、replayable=False，保留 undo。将 SetVertexNormal 独立映射，移除 maya_menu_catalog.py 原禁用原因，避免 modeling_mesh.py 的 rotate、point_to_target 再领用此标识。菜单和选项框可共用同一对话框。外部注册使用 vertex_normal.classes。

- editmesh_tools.cc:10026–10122 的 mesh.normals_tools(mode='PASTE', absolute=False) 归一化物体局部方向，True 使用目标点减顶点坐标。小于 1e-4 的向量原生可能空操作仍完成，先拒绝非有限或过短向量。独立 XYZ 字段默认 +Z，只有确认时临时借用 ToolSettings.normal_vector，finally 恢复完整原值。外层 REGISTER、UNDO，子调用不另入栈。取消没有预览写入或选区转换。
- bmesh_mesh_normals.cc:2011–2119、2246–2266 显示点模式覆盖选中点全部分裂角，边面模式会扩展平滑扇，混合模式还依赖选择历史。首版只处理一个处于编辑状态的网格、纯点模式、有面角的点。触及隐藏面或独显范围外的面一律拒绝。使用原生角层，不合并锐边，不改其它点方向。原生会给所有参与编辑且有面的网格准备 custom_normal，故不接受多物体编辑。共享同一 Mesh 的实例暂不开放。写入前先归一化输入，以免分量限幅导致方向偏移。
- Mesh.normals_split_custom_set（rna_mesh_api.cc:141）要求完整 Mesh 角数组，无法在编辑 BMesh 上只提交目标点。无需退出编辑、重建整层、添加修改器或计算法线。首版不支持法线锁定。
- 私有窗口已使用带锐边的两个面，选中共同顶点，输入 (0, 3, 4)，该点不同扇均接近 (0, .6, .8)，其它点、锐边、选择和剪贴板原样，一次撤销恢复。取消与隐藏关联面时不能创建法线层。弹窗取消与零向量拒绝通过。提交测试通过操作器显式传入方向，待 L04 补真实文本框输入。

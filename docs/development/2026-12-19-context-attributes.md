# 右键对象属性与网格命名属性

Maya 2026 本机 others/dagMenuProc.mel 第 2430、2620 行以短名显示对象，showEditor 接收捕获的完整对象。第 1801–1805 行调用 editMetadataWindow.mel 的流与成员编辑器。Blender 的 DATA_PT_mesh_attributes 可管理原始网格的命名属性、域和类型，不提供同构的 Maya 流、成员值和可视化。

- object → context.object_attributes。保留实际对象名和省略号。原生分发层必须在释放时复核原选中活动目标、视图层和选择身份。模块要求当前窗口原视图的可见活动对象仍被选中，调用现有 Attribute Editor 的 menu_panel(ATTRIBUTE) 和 attribute_tab(OBJECT)。不切工作区、打开新窗口、写入固定属性页或替换选择，脱离与布局锁沿用坞站策略。
- metadata.edit → context.mesh_attributes。文案用 Mesh Attributes… / 网格命名属性…，其余元数据流、可视化行维持禁用。限物体模式、本地可编辑单用户网格。MESH_UL_attributes 不显示内部层，原生移除操作按活动索引执行，若活动层被内部标志隐藏则拒绝此入口。
- 通过 wm.call_panel 弹出单次 VIEW3D_PT_axismeld_mesh_attributes。原生 MeshButtonsPanel.poll 需要 context.mesh 和兼容引擎，绘制还用到 context.object。只在本次 poll/draw 补齐上下文，通过 layout.context_pointer_set 把原对象、网格传给子按钮。geometry_attributes.cc 的添加、删除与转换用 object::context_object 解析目标。调用原生 DATA_PT_mesh_attributes.draw 保留属性重命名、内建过滤、警告和操作器，关闭后不保留 Python 对象引用。打开面板本身不提交几何或属性变动。

待验当前活动对象与预选不一致、右键按住期间更换目标、坞站已显示/隐藏/锁定/脱离、属性编辑器固定页不变、同名对象、共享网格与内部活动层禁用、弹窗列表重命名及原生添加删除后撤销、属性操作上下文和取消。开发阶段仅编写候选，集中编译与验证后置。

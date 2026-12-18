# 右键绘制已有网格颜色属性

Maya 2026 的 others/dagMenuProc.mel 将 Paint Select、3D Paint 与 artBuildPaintMenu 产生的可绘制属性分列。AxisMeld 已有前两项，Color Sets 也能单独选择活动颜色。保留这三条，只将原 paint.attributes 占位改成“顶点绘制颜色属性…”。范围是 Blender 顶点绘制支持的顶点和面角、字节色和浮点色，排除内部属性，不提供新层、纹理、权重或任意节点属性。

固定 ID context.component_menu.paint.attributes 绑定 context.paint_color_attribute，进入已有 component 目标检查，复用 context_colors 的活动网格与本地单用户、单场景保护。另需单选可选实体网格、有面、可写、原生模式 poll 通过。弹窗使用原生名称搜索，标明当前目标物体、域与存储类型。源视区、物体及网格身份、颜色目录、原活动与默认颜色在确认前复核，不靠显示名选择物体。不开弹窗时不读取每点颜色，弹窗只保存标识与属性描述，不持有 RNA 包装器。

paint_vertex.cc 的 ED_object_vpaintmode_enter_ex 会调用 ED_mesh_color_ensure。mesh_data.cc 在活动颜色有效时直接返回，否则会创建新层并设为默认。因此只在已存在的颜色属性设为活动并回读一致后调用原生 paint.vertex_paint_toggle。无活动颜色且名称为空时允许从真实列表选取；有陈旧活动名称时要求先修正。取消不写。失败先退出本次进入的绘制模式，再用原活动层或空值恢复，若宿主拒绝恢复则报告并保留撤销步。选层与模式切换由外层操作器负责一次撤销。不改渲染默认、颜色值、遮罩、材质或视区着色方式，后续笔触由原生绘制管理。

待集中手验。两层顶点与面角色交叉切换，渲染默认不变、保留遮罩、单步撤销、取消、无可用层、同名换网格与原活动层变化、共享及只读对象，以及原 Color Sets 与 3D Paint 入口。当前阶段未执行验证。

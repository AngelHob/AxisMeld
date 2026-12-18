# Panels → Layouts 的单视图与四视图

现有六方向不缺。space_axismeld_dock.py 的 Panels → Viewpoint 已调用 VIEW3D_MT_view_viewpoint，六项源自 view3d.view_axis。热盒静态参考的正交相机列表为空，viewport_actions.insert_lists 在实际快照填入六个 panel.axis.*，view3d_axismeld_views.cc 将 Side 映射为 RIGHT，保留其余五个正交方向。Maya 的 New 是创建相机，保留未接状态，不当作切视角。

Maya 2026 本机 buildPanelPopupMenu.mel 第 385、402 行及 defaultRunTimeCommands.mel 第 7192、7234 行证实 SingleViewArrangement 和 FourViewArrangement 指向单一、四分区目标。此处只接热盒 Panels → Layouts 的这对行。AxisMeld 已有 view.toggle_quad 和原生 SCREEN_OT_region_quadview，保留已有顶栏按钮与键盘行为。使用原生当前区域四视图及会话缓存，不拆分 Area、不按 Maya 保存布局创建四个独立编辑器。

点击前和派发时都验证区域数、当前窗口区与视图、相机和局部视图、布局锁与模态。已达目标的行禁用，绝不将重复操作变为反向切换。沿用原热盒关闭后同一窗口区的同步四视调用，不重新选择最大视窗。现有 preserve_active_view 与四槽缓存负责返回时保留各视角，后续不读取可能已失效的源 Region。活动模式沿用物体与网格编辑，XR 受原生检查约束。

集成断言：单视图时只有 Four Panes 可用；四视图中从不同子区选择 Single Pane 应保留该区视角，再次进入四视图应恢复缓存；已达目标的命令直调不得改变状态。核查窗口和 Area 数、场景相机和选择不变，锁定、相机及局部视图拒绝，其他分类与旧按钮无变更。

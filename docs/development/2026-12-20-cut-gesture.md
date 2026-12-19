# 多切割切换相对角参考边时同步落点和交点

现有行业键图用 A 切换约束，R 循环相对角参考边。WM_modal_tool_handoff_set 已在相对角有候选时保留 R。维持这个优先级。

editmesh_knife.cc 的 KNF_MODAL_CYCLE_ANGLE_SNAP_EDGE 仅调用 knife_snap_update_from_mval(kcd, kcd->curr.mval)。输入来自上一次约束后的落点，而且这个引用指向的 curr.mval 会被 knife_pos_data_clear 清空。即使端点已更新，do_refresh 只刷新重绘和状态栏。下一次按下左键若中间没有移动事件，knife_add_cut 仍从旧的 linehits 取交点。

仅在 AxisMeld 刀具已启用分段吸附设置且有正在绘制的线段时，参考边循环后用当前事件区域坐标和已有 knife_update_active 一并求当前吸附点及线段交点，沿用与 A 切换角度模式相同的刷新方式。普通 Blender 分支、Ctrl+D、Q、Alt、整刀确认与撤销、环切和切割拓扑算法保持原样。

待验时用斜四边形从顶点起刀，让两邻边夹角不为步长整数倍。进入相对角模式并移到对边附近，按 R 后保持鼠标不动立即落点，确认预览交点和最终切口一致。无参考边时仍允许 R 交接。

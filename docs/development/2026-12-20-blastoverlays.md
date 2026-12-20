# R380 拍屏叠加选项

沿用 render_opengl.cc 的显式 AxisMeld 视区动画拍屏分支，仅当 axismeld_playblast_types 非负时读取隐藏且不记忆的 axismeld_playblast_overlays。默认 -1 继承视区，0 到 63 为六项独立可见值的完整快照。每帧由 opengl_playblast_view 构造短期 View3D 副本，在副本上按位写入，不向源视图或场景回写。普通渲染、序列编辑器和无视图路径照旧。

按 rna_space.cc 映射，位 0、1 为 gridflag 的地面与正交网格，位 2、3 反向映射 overlay.flag 的隐藏原点和隐藏运动路径，位 4 为 flag 的选中轮廓，位 5 为 flag2 的显示标注。保留叠加总开关、全部原点或仅选择、坐标轴及其它显示位，不创建运动路径或标注。

ED_view3d_draw_offscreen_imbuf 将副本经 ED_view3d_draw_offscreen 传给 DRW_draw_render_loop_offscreen。Overlay 沿用视角、模式、已有数据与总开关条件。draw_context.cc 在视图后处理读取标注位，离屏传入空上下文，支持原生三维标注，屏幕空间标注仍受上下文限制。

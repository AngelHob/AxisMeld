# R675 拍屏的编辑叠加过滤

沿用 R669 的菜单分发和已有动画视区拍屏边界。只在指定 axismeld_playblast_types 时读取隐藏参数 axismeld_playblast_edit_overlays，-1 表示沿用，0 到 15 是独立于旧六位的允许掩码。每帧在 opengl_playblast_view 的局部副本中只减不增，保留叠加总开关、文本开关、索引、其他显示设置和原视图。

- 位 1 对应曲面控制网格。overlay_curve.hh 在旧式曲面编辑叠加中直接读 V3D_OVERLAY_HIDE_SURFACE_HULLS。位未置时隐藏，仅屏蔽曲面控制线。
- 位 3 对应编辑网格测量。overlay_mesh.hh 及 draw_manager_text.cc 读取边长、边夹角、面角和面积四项，overlay_instance.cc 在非纯深度的叠加输出调用 draw_text。位未置时取消这四项，置位沿用原有组合。只有编辑模式、对应可见选择与绘制条件满足时才有此类标签。
- 位 0 和 2 保留。ED_view3d_draw_offscreen_imbuf 调用 ED_view3d_draw_offscreen 时传空上下文，曲面 CV 的 ED_view3d_axismeld_controls_hidden 在此路径直接返回 false。选择手柄在交互视区的 selection_handles_draw_or_pick 中绘制，离屏路径不调用。两者均不提供拍屏切换入口。

普通静帧、序列编辑器、无覆盖的动画渲染不变，不调整绘制引擎。

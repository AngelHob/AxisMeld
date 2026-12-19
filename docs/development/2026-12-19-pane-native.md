# R9 · 当前面板切换到视频序列编辑器

基线 81bed4a7d03。polygon_extras.py 创建的构建平面是带 _axismeld_construction_plane_v1 标记的普通网格。construction_visibility.py 的显隐针对整个视图层。layer.cc 的 BKE_base_is_visible 按局部视图、物体类型与集合过滤，无法单独过滤带标记的网格。修改局部位会破坏用户已有的独显组合，只画遮罩也不能让原生拾取和吸附同步。Show → Viewport → Construction Planes 保持灰显。

热盒 Panels → Panel → Camera Sequencer 原位改标 Video Sequencer（视频序列编辑器）。这是 Blender 的视频序列编辑界面，可查看现有场景片段，不提供 Maya 镜头管理，不新建场景、剪辑或摄影机。主视图的面板分组已有 SEQUENCE_EDITOR，直接复用，不增加另一项。热盒使用固定 panel.camera_sequencer，沿用 PANEL_ROWS 和 PANEL_EDITOR_LABELS 的父级、来源、布局锁与松手检查，原生解析同时约束行与父级，禁用选项和子行。

space_axismeld_dock.hotbox_change_panel 在原区域切换编辑器。新建时使用 Blender 自身的序列时间轴默认值，已有编辑器恢复其原有视图类型，包含用户选择的纯预览。沿用 SEQUENCER_HT_header 的返回按钮和区域历史。不复用新窗口路径中强制切换预览与序列的逻辑。

待验收用 R3 驱动检查锁定拒绝、原视图指针、已有序列编辑器模式回读、其它区域和窗口数量、场景摄影机及序列内容不变。

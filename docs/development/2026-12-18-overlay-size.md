# Display → Polygons → Vertex Size…

Maya 2026 的 defaultRunTimeCommands.mel 把 ChangeVertexSize 和 ChangeEdgeWidth 分别交给 initHUDScripts.mel 的 setVertexSize（1214）及 setEdgeWidth（1247）。前者设置 sizeVertex，后者仅设置 sizeBorder。两者都可按选择或全局生效。Blender ThemeView3D.edge_width 会改普通边，缺少同等的独立边界宽度控制，保留 Edge Width 灰项。

Vertex Size 复用主菜单及热盒的原 RTC。在物体或网格编辑模式打开确认框，明确影响所有 3D 视窗、可能按用户偏好自动保存、场景撤销不可恢复。对话框仅编辑临时整数，范围按 rna_userdef.cc 的 ThemeView3D.vertex_size 为 1–32。屏幕尺寸还经过 overlay_private.hh 和 overlay_instance.cc 的原生像素换算，未承诺逐像素一致。

仅点确认且活动主题身份和原值均未变化时写 preferences.themes[0].view_3d.vertex_size。直接执行、取消、值未变时不写。保留原生通知与偏好持久化策略，不调用保存，不启用叠加层，不切选择模式，不添加撤销步或热盒重放。

集成后在隔离偏好下对照菜单与热盒。拖动临时值、Esc、直接执行均须保持原尺寸和偏好脏状态。确认后仅该全局主题值变化，另一视窗可见，再次打开读到新值。第二窗口先改主题尺寸时旧框确认应拒绝。

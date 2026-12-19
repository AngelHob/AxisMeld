# Shift+右键面映射

仅在 context.modeling_face_menu.mapping 的原六行与各自 .options 单元分派。复用 workflows.uv.VIEWPORT_ACTIONS 的 planar、cylindrical、spherical、automatic、camera_based、normal_based。物体菜单保持不变。3D 路径的 projection._plane 固定 AUTO，不借改 UV 编辑器 mapping_axis 代做 X/Y/Z，因此三条定轴投影仍禁用。

只接受源 3D WINDOW 中本地可写单用户网格、单物体编辑、纯面域、活动 UV 层和已有真实面选择。热盒构建共用一次能力缓存，只取现有选择数量与原生入口可用性，不在每次开热盒时用 Python 扫过全部网格面。忽略悬停计数。分派前不用缓存，复核来源、可见性和选面，拒绝隐藏面或独显外选择。先经 viewport.ready 的 mesh_busy 保护，再读 BMesh。调用方还须将所有命令纳入 requires_explicit_selection，阻断 edit_preselection 先临时选面再执行。

正文直接执行 axismeld.uv_viewport，使用现有 source_token 和活动网格、UV 层 stamp。选项按同一入口的 options_only 打开既有弹窗，只调整工具参数。平面与法线沿用各自法线聚合方式，柱面、球面沿用原生物体方向，自动映射沿用智能投影；相机映射取场景摄影机，未指定时禁用，不回退到自由视图。不增加撤销层、不改 UV 模块、键图或场景设置。

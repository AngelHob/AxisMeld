# 视区显示过滤补齐

本机 Maya 2026 scripts/others/createModelPanelMenu.mel 使用 modelEditor 的 hairSystems、locators、bluePencil 参数显示和查询当前视区的三类内容。AxisMeld 的 Show → Viewport 及对应热盒沿用同一组 VIEWPORT_FILTERS。现有物体类型面板、预设、骨骼、运动轨迹、网格、选择轮廓和独立显示均保留。仅补三处，采用实际作用范围做名称，保留热盒中各自原有位置。

- Hair Systems → 毛发曲线（Curves 物体），使用 show_object_viewport_curves。旧 Curve 的 NURBS、贝塞尔及折线由原来的单数 curve 开关控制。粒子和修改器不变。
- Locators → 空物体（含图像）。show_object_viewport_empty 影响所有 Empty，包括图像、辅助控制器和实例空物体。不承诺单独控制定位器，不触及相机背景。
- Blue Pencil → 视区批注。使用 overlay.show_annotation，仅控制 Blender 批注。显示受原生叠加层总开关约束，绝不切换总开关或蜡笔物体。

依据为 rna_space_api.cc 中 Hair Curves、Empty 的独立类型位及 rna_space.cc 的 V3D_SHOW_ANNOTATION。原生操作已满足范围。按定义末尾追加枚举，保留原位序。热盒只匹配固定面板根、原 ID、路径、空 RTC，避免误启用同名 Playblast 项；仍用 M3 检查当前真实状态及来源。原 All/None、视区预设继续只处理物体类型，包含前两项，不包含批注。显示操作不改选择限制、用户场景、独显成员、偏好或其他 SpaceView3D。四分视图沿用 Blender 同一 SpaceView3D 共享显示设置的规则。

待集中手验。并列两独立视区，分别从主菜单和热盒操作并交叉检查勾选。检查旧式曲线与毛发曲线互不影响，空物体与图像空物体同时切换，相机背景保留，批注与蜡笔独立，叠加关闭后不自动开启。检查预设/全部/无、独显切换及同名 Playblast 条目。此阶段不生成、不执行验证。

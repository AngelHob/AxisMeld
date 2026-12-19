# 修改 → 绘制属性工具与选项

Maya 2026 ModObjectsMenu.mel 的 ArtPaintAttrTool 与 ArtPaintAttrToolOptions 已由 modify.paint_color_attribute 和 .options 接入单个颜色属性绘制。保留这两个标识、原有颜色确认流程和物体右键的颜色专用路径。仅修改菜单及对应热盒允许从已有可写顶点组进入权重绘制。二者均可用时默认选择颜色，只有权重时明确显示绘制模式与组名，选项格确认后同步打开工具设置。ScriptPaintTool 仍不可用。

沿用 context_colors 的目标判据和 object_modeling_targets 的单选保护。另限本地、单用户、单场景、有面、具备活动组的网格。允许已有绑定、父级、动画数据、形态键与修改器。paint_weight.cc 在进入时调用 vgroup_sync_from_pose，object_modes.cc 进入时检查骨架是否选中，退出时会对可见关联骨架退出姿态模式。因此只允许关联骨架在物体模式，防止替换目标或退出既有姿态。paint_vertex_weight_utils.cc 的 X 镜像组可在首笔新建组，故此组合拒绝。保留原生绘制遮罩与自动归一化，后者开启时提示可能联动其它未锁定组。禁止多组绘制与锁定目标。不修改用户绘制偏好。

菜单读取不扫描顶点权重。弹窗记录原视图、物体与网格、组目录及锁定、活动组和归一化状态，确认时复核，仅按精确名称接受原有组。复用 paint_reduce_weights._enter 的组切换、笔刷检查、工具设置、失败回退与 paint_return 的 Q/W/E/R 退出。确认前不切换，未开始绘制时不写权重。绘制该组会影响所有使用者。

待验无色层绑定网格、颜色与同名组、锁组、骨架姿态、切换活动组、改名或换选、取消、选项设置与退出，右键保留原能力。

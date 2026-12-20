# R381 拍屏显示中的五项叠加过滤

在 playblast_display 的同一个视区会话中增加六位显示掩码。原 Maya 行 grid、pivots、motion_trails、selection_highlighting、blue_pencil 对应 Blender 地面或正交网格、物体原点、运动路径、选中轮廓、标注。不改物体枢轴、选择和蜡笔对象，不改变世界坐标轴。

- capture_overlays(context, override) 返回覆盖值、源值、宿主支持状态及 show_overlays。位 0 到 5 依次为 show_floor、show_ortho_grid、show_object_origins、show_motion_paths、show_outline_selected、show_annotation。启用覆盖时首次复制视区值，关闭后保留自定义，跟随时只返回 -1。旧宿主没有 render.opengl 的整数 axismeld_playblast_overlays 时保留其余过滤能力。
- 沿用当前区域的正交侧视判定。网格单项和全部显示、全部隐藏仅更改两种网格中当前使用的一位，保留另一位。分区共用一个 SpaceView3D 的覆盖。主开关关时各行禁用且不勾，全部操作仍可预设五项，不强行打开主开关。
- 顶栏和热盒共用 ROWS、menu_state、available、checked 和 run，沿用原有会话身份、变更序号和重载清理。确认框与实际拍屏由调用层消费快照，脚本不写源视区。

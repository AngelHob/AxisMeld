# NURBS 转可编辑细分副本

Maya 2026 的 CreateSubdivSurface 与 CreateSubdivSurfacePoly 都先经过 performSubdivCreate，但 doSubdivCreate 分开处理曲面与多边形。当前 Modify → Convert 的第二项已有 mesh.subdivision_modifier。只补第一项和选项格，均打开确认框。保持已有 Smooth、数字键预览、代理、原生多边形转换原样。

仅物体模式下单个本地、可见、静态、开放的 NURBS 面片。沿用 surface_seams 对静态网格输出的目标和快照保护，拒绝镜像、隐藏控制点、退化和无法确认规则投影的采样网。只从 axismeld_parameter_samples 的归一化 GRID 采样生成独立四边笼。两向各 2–64 段，默认 16 段。按 Blender DL_SURF 的 V 快序对应到采样的 U 快序，保持原生面方向。离散采样再细分会平滑和缩边，不能保证误差上限。无 Maya 多层细分、历史连接、材质或原数据复制。

默认世界 +X 偏移为控制笼世界包围盒宽度加最大边长的一成，正权重使采样落在控制笼包围盒内。对话框明确距离，允许输入 0 保持原位，可能重叠时提醒。选中新物体，原件留在原处。新网格可独立编辑，使用 Blender 标准边点折痕。物体禁止渲染、修改器只用于视区。沿用 smooth_display 新建受管 Catmull-Clark 修改器并显示未变形编辑笼，细分 1–3 级沿用 subdiv_smoothness 的签名规则。保存重开后仍有原生网格和修改器，原有会话身份策略不放宽。

确认前复核视区、场景、活动集合、目标和控制点。先完成采样与规则性判断，再建网格。失败移除新块及本次预览登记，恢复原选择，若清理异常则保留撤销机会。无额外常驻状态。

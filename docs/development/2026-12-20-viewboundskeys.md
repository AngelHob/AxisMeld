# R375 选择常规着色后退出临时网格包围盒

沿用[视区包围盒设计](2026-12-19-viewport-bounds.md)的显示互斥规则。以当前 SpaceView3D 的 axismeld_mesh_bounds 为唯一状态，不改物体显示类型、材质或集合。重复选择当前实体模式也表示退出包围盒。

- 4、5、6 经 adapter.run，保留 5 清理选中范围和三角面平光、6 切材质预览并关闭场景灯的行为。Flat All、Shaded Selected 和 Flat Selected 走 flat_viewport.run。显式切换顶点色预览走 color_preview.apply。面板标题中键重复的直接 RNA 写入走 panel_repeat.run。
- 仅在目标属性写入成功并回读一致后调用 flat_viewport.exit_bounds(view)。不在可用性、勾选态或通用 reset 中提前清除。旧宿主没有该字段时不动作。叠加、阴影、场景世界等独立选项保留当前显示模式。
- 7 走 viewport_actions 的场景灯光路径，保留材质预览或渲染视区的原限制。热盒材质预览、灯光模式和原生直写控件由主线分别在成功路径接入。

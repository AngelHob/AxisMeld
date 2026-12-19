# 视口照明菜单中的实体阴影

Maya 2026 createModelPanelMenu.mel 第 2804–2842 行在 Lighting 菜单中查询并切换当前 modelEditor 的 shadows。AxisMeld 的 2026-12-18-panel-shading.md 已为热盒提供 view.shadows，但 VIEW3D_MT_axismeld_lighting 在实体模式只列出光照类型，用户还得打开着色设置才能找到阴影。

在实体光照类型下方补回“阴影”，与热盒共用 view.shadows 的状态、准入和执行。来源须是本区，防止窄窗或区域失效时回退到另一处。保留半透明透显和编辑面独显限制。紧随开关的“阴影强度”直接使用本视区 View3DShading.shadow_intensity，原生范围 0–1，关闭阴影时禁用并保留原值。沿用 Blender VIEW3D_PT_shading_options 的语义。原生 Shadow Settings 内的方向、偏移和聚焦属于 Scene.display，不放入该处。

仅改变视口照明菜单。材质预览、渲染、线框、场景灯光、快捷键及两排常驻控件不变。后续实窗关注双区独立、热盒状态同步、透显和面独显保护及关闭后强度保留。

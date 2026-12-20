# 蜡笔洋葱皮编辑器

Windows → Animation Editors → Ghosting Editor（OpenGhostEditor）在 Maya 主视区打开 Blender 原生蜡笔洋葱皮设置浮面板。仅活动且在本区可见的蜡笔物体可用。菜单与热盒共用目标身份，记录场景、视图层、视区、物体、数据与活动图层。打开不改选择、模式、叠加层或工程，不提供网格残影。

- 复用 `window_motion_paths` 的 `wm.call_panel(keep_open=True)` 模式。每个控件直接读写当前 RNA，保留 Blender 原生编辑与撤销行为，无自建缓存。视区的 `overlay.use_gpencil_onion_skin` 和“仅活动物体”独立于数据设置。依据 `gpencil_engine_c.cc`，隐藏叠加层或播放时提示预览暂停，不改变主开关。
- 活动图层提供 `use_onion_skinning`，不批量改其他图层。其余设置复用 `properties_data_grease_pencil.py` 面板，绝对模式按帧、相对模式按关键帧、选中模式沿用原生帧选择。色彩、透明度、帧类型、淡化、循环均使用原生字段及模式限制。
- 多用户提示共享影响，按 Blender 原生规则限制颜色值及显示组。链接、覆盖和不可编辑数据只读，视区开关仍可操作，不复制数据或改绘制引擎。

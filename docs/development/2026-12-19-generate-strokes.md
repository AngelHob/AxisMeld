# Generate 中的蜡笔笔画编辑

Maya 2026 的 paintEffects/buildCreatorMenu.mel 与 startup/defaultRunTimeCommands.mel 将 SimplifyStrokePathCurves 接到 simplifyStrokes 4，PfxFlipTubeDir 调 changeTubeDirection 切换默认笔刷的 tubeDirection，PfxBrushTransfer 在 reparentStrokes.mel 中要求两个曲面或两个网格。Blender 入口只借用这些菜单位置，必须保留下列实际名称和作用提示，不改默认笔刷，不转移表面绑定。

- 简化所选蜡笔笔画 / Simplify Selected Grease Pencil Strokes。grease_pencil.stroke_simplify 使用 FIXED 一步隔点简化，保留首尾。仅接受选中开放折线且至少一条有中间点。使用原生调整上一步操作面板。
- 反转所选蜡笔笔画方向 / Reverse Selected Grease Pencil Strokes。stroke_switch_direction 反转点序。
- 分离所选蜡笔笔画到新物体 / Separate Selected Grease Pencil Strokes to New Object。separate(SELECTED) 移走整笔画，原物体可能变空。限无堆栈、父级、动画、层组、遮罩、共享与材质覆盖，单层唯一帧，当前帧正是键所在帧，源仅在当前可写可见集合。保留原生分离后的物体选择。

grease_pencil_edit.cc 的简化和反向走 retrieve_editable_and_selected_strokes，分离走 retrieve_selected_points，后者不负责材质锁或整笔画。三个入口都要求原 3D WINDOW 内唯一本地可编辑蜡笔、笔画域、非多帧、唯一可编辑层为活动层，当前图画单用户。拒绝点域残留选择、隐藏或锁定目标、空选。按原生缺失 .selection 表示全选。仅访问当前图画，批量取属性，三行共享一次选区分析。菜单失效后执行入口重读上下文，调用方负责按下至释放的来源身份校验。单次原生操作带撤销，不注册包装操作器，不切模式、改选择或使用计时器。

待验简化及 F9、反向和分离撤销，部分点、隐藏与锁定材质、共享图画、多帧、非当前键、空选和变更来源。

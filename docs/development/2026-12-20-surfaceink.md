# R714 · 蜡笔表面投射设置

Maya 2026 的 startup/defaultRunTimeCommands.mel:19305 和 paintEffects/creatorNamedCommandSetup.mel:108 通过 dynWireCtx -ss -dp 1 指定绘制表面。沿用 Generate 的 make_paintable 行，名称改为“蜡笔表面投射设置…”。保留原有“在表面绘制”和“在视图平面绘制”两个单选动作。

Blender VIEW3D_PT_grease_pencil_origin 的四个 ToolSettings 属性足以表达放置方式、偏移、仅投射到选中物体、吸附点范围。grease_pencil_utils.cc 的 DrawingPlacement 使用绘制当时的视区深度，未命中时可退回原点平面。paint.cc 的 StrokeSnapMode 决定全部点、两端或首点。仅选中选项随着实际选择变化，不存取目标列表，不保证某一物体可画。设置为场景工具设置，影响共用场景的新绘制，不改选择、已有笔画、材质、笔刷、物体标记或锁轴。

仅在原 Maya 视区、当前蜡笔绘制模式及可写场景下，通过 _after_hotbox_release 复核来源后打开确认框。默认提议表面，保留其余数值，允许改回原生四种放置方式。当前模式不使用的字段不提交。关闭或失效不写。写入失败按原值回退。视区切换、活动项、工具、现有设置或恢复记录改变时拒绝提交。

恢复使用会话内按场景 UID 及 ToolSettings 身份保存的最初值和最近写入值，不保存 RNA 活引用。连续调整后可一次恢复。外部改动造成值不匹配时不允许恢复，之后新一轮从当时实值开始。载入文件和注销时由上层调用 clear()。场景工具设置沿用 Blender 自身保存规则，不依赖模型撤销栈。

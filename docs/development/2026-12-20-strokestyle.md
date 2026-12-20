# R710 · 生成菜单中的蜡笔材质传递

Maya 2026 的 startup/defaultRunTimeCommands.mel 19379–19397 将读取、应用到所选、应用到上一笔分别挂到模板笔刷操作。Blender 只映射物体活动材质槽与蜡笔笔画材质索引。取材质要求单条选中，指定材质接受多条。固定笔刷材质、点半径、压力、笔刷资产及材质本体均不写入，活动槽不保证覆盖笔刷固定材质。原生设置统一粗细会覆盖压力差异，不能反推出绘制时的半径。

- 沿用 hotbox_generate 的窗口和预设检查、generate_strokes._scope 的整笔选择、单层可编辑、单用户当前帧、可见未锁材质及撤销要求。两行共用本次菜单读取结果，提交前重新读取。无槽、目标不可用、无实际变化时禁用。
- grease_pencil_edit.cc 中 set_active_material 取选择中的第一条，故限制单笔。stroke_material_set 显式传空 material 走活动槽，避免跨库同名查找。grease_pencil_fills.cc 中 selected_mask_to_fills 会扩展所有相同非零 fill_id，若存在同组未选笔画则拒绝整次指派。仅调用一次原生可撤销操作，保持工具、模式与选择。
- Apply Settings to Last Stroke 继续不可用。sculpt_paint/grease_pencil/paint.cc 可在序列两端加入笔画，之后还可重排、复制。[GP_refine_strokes 的现成实现](https://github.com/Pullusb/GP_refine_strokes/blob/master/gpfunc.py#L669) 使用尾项，不能证明最近一笔。用户可自行明确选中一笔后应用。
- 接口遵照 generate_strokes 的后缀与同次 cache 约定，也接受 generate. 前缀。target 返回只读当次来源和所选索引、槽身份，不能用作后续写入索引。操作在真实视区同步执行，无额外注册。

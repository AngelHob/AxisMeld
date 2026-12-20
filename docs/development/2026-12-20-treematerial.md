# R656 大纲材质行的关联对象选择

Maya 2026 的 OutlinerEdMenu.mel 在材质项提供 Select Objects with Material。Blender 已有 OUTLINER_OT_id_operation 的 SELECT_LINKED，经 id_select_linked_fn 到 object_select_all_by_material，遍历 visible_bases 中可选且未选的物体，按实际材质槽引用追加。右键建立大纲选择的过程、原生选择同步和撤销均保持。

仅在 Maya 视图层大纲动态枚举中，活动行是选中的真实材质 ID 且当前展开的原生处理行均指向同一材质时，替换这一项的名称和说明。允许同一材质重复出现在多个物体下，混合不同目标时沿用通用名称。中英文分别遵循界面及工具提示翻译偏好。保留枚举标识、顺序、操作器、其余菜单和实际处理范围。

# 物体右键的颜色集

Maya 2026 dagMenuProc.mel 的 createColorSetMenuItems 分为 colorSetEditor 和 polyColorSet 当前集选择，后者还有逐实例颜色集。Blender 存在网格级 POINT/CORNER、FLOAT_COLOR/BYTE_COLOR 属性。该入口不映射逐实例颜色、材质或视图着色。

1. context.color_editor 打开 space_view3d_toolbar.py 的 VIEW3D_PT_slots_color_attributes。原生 MESH_UL_color_attributes 显示域和存储类型，选中行切换 active_color_index，相机图标单独触发 geometry.color_attribute_render_set。增删、改名和转换继续由同一原生面板提供，不另造列表。允许空网格颜色目录，从加号主动创建。
2. context.color_sets 调用 modeling_mesh.py 已注册的 color.attribute_active，按属性名搜索并确认，沿用 modeling_mesh_ops.py 的活动颜色属性赋值和撤销。缺活动色时用编辑器先选或创建。两个入口打开时都不更改属性或补建默认色，不把弹窗当作可自动重复的操作。
3. 分发层核对右键目标和选择没有变化，模块在执行前重查物体模式、当前可见选中的活动网格。只操作活动项，不按名字查对象。共享网格、跨场景物体、链接及库覆盖不在右键提供写入口，不拆分数据。原生属性编辑器和其他菜单仍可按原行为管理共享数据。选择与编辑分别使用原生对话框和弹层，后续控件遵循 Blender 原生上下文与撤销规则，不增加后台监听。

待统一验收空目录、取消搜索、活动色与渲染色相互独立、顶点和面角颜色、相同名称的不同物体、共享与链接限制。避免把 Maya 的逐实例表示或一键撤销整个编辑器操作计为已支持。

# 按当前网格选择模式打开相似选择

2026-09-14-maya-menu-binding-review.md 第 88 行指出 SelectSimilar 曾固定到顶点法线。此次将 Select → Similar 和组件右键 Select Similar 主行映射到 selection.similar，通过固定 wm.call_menu 打开 Blender 默认 Shift+G 使用的 VIEW3D_MT_edit_mesh_select_similar（space_view3d.py:1924、blender_default.py:5662）。网格编辑模式按已选组件工作，不提交指针预选；混合模式依原生点、边、面优先级，保留原生 Face Regions。阈值与比较交给后续原生命令。无自动相似推断，不提供物体模式和 Maya 选项框，不新增快捷键，不改变现有单项过滤命令。

editmesh_select_similar.cc:355、804、1170 检查原生隐藏标志，无法识别按视窗保存的面范围。新入口在存在面独显时拒绝，普通局部视图无面掩码仍可用。无选择、非交互调用也拒绝。打开菜单不提交撤销或最近历史。沿用原生菜单项自身的撤销处理。

## 接入与验证

1. 用 tools/axismeld/generate_modeling_allowlist.py 从建模命令表生成原生许可清单。
2. 仅在 source/blender/axismeld/AXM_context_modeling.hh 的 component_menu_allows_command 增加 {"context.component_menu.select_similar", "selection.similar"} 且 component_menu_selection_wide 新增同一命令后，才合入 context_hotbox.py 和 axismeld_component_companion_test.py。否则 view3d_axismeld_hotbox.cc:651、1396 会整树拒绝，或第 929、1553 行限制为物体模式。保留 options 禁用。两处和生成的命令表应在同一提交中。
3. 实窗 axismeld_native_modeling.py --only similar 确认物体模式、空选和非交互调用都被拒绝。从热盒派发后在原生菜单选材质，立方体共用材质的五个面入选，第六面不变。一次撤销恢复单面选择，条件菜单不入最近历史。点、边、右键悬停和独显联动在 L04 补查。

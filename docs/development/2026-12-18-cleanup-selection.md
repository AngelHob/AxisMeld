# 网格 · 清理（仅选择问题组件）

主行 CleanupPolygon 只打开「选择问题组件」对话框。保留 modeling_mesh.py 既有删除、溶解、平面化等独立操作，移除六条重复的 Maya 标识与 maya_menu_catalog.py 原灰项原因。按 _edit 注册 mesh.cleanup_selection，category='Mesh'、section=('Clean Up',)、requires=''、invoke=True、replayable=False，操作器 axismeld.cleanup_selection。无需预选，不改拓扑，不声称完整实现 Maya Cleanup。

单个本地独占网格在完整可见、非局部视图、纯点/边/面编辑模式执行。三类原生操作遍历所有编辑对象，不读取视窗的独显掩码，且 extend=False 在检查前清空选择。仅在当前域提供下列两项，使用 BMesh 同一判据只读预检。无结果或已准确选中时取消，不清空选择或历史。其它情况由原生操作替换选择，报告当前域计数，外层一次撤销。

| 选择模式 | LOOSE | 另一项 |
|---|---|---|
| 点 | 不接任何边的点 | NON_MANIFOLD，Blender 的非流形点（可含孤立点） |
| 边 | 无相邻面的边 | NON_MANIFOLD，仅三面及以上共边，不含普通开口边 |
| 面 | 每条边均为边界的面 | NGON，五边及以上 |

依据 editmesh_select.cc:4918–5096、6012–6114 和 bmesh_py_types.cc:525。显式关闭不相关的非流形筛选项，不切换模式，不运行修复操作，保留 Blender 原生选择联动。混合模式、隐藏组件、共享网格或上下文变更拒绝。无全网格副本，菜单绘制不扫描几何。

实窗 axismeld_native_modeling.py --only cleanup 已通过。在四边面与五边面共边的网格上，查找孤立面保留原选择。确认 NGON 后仅选中五边面，一次撤销恢复四边面，点边面数不变。其他选择域与隐藏组合在 L04 补查。

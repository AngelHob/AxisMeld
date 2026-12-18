# 修改 → 搜索并替换名称

现有主菜单和热盒有 Blender 批量改名，但普通入口不保证初始范围和动作。针对 SearchAndReplaceNames，复用 wm.batch_rename 的原生对话框，使用选中物体和仅一条空白查找替换规则作为起点。对应 scripts/startup/bl_operators/wm.py 中 WM_OT_batch_rename._data_update、_apply_actions 和 invoke。

- 由共享的建模命令表声明物体模式入口。绘制和执行需要有效 3D 视图与可改名的选中物体，沿用原生可编辑过滤。菜单和热盒同一语义。仅交互调用有效，弹窗自行确认或取消。每次构造全新的动作列表，不沿用上次可能作用于所有对象的历史操作。
- 对话框中用户仍可主动调整范围和规则。原 Blender 批量改名和活动项改名入口保持不变，前缀层级改名仍保留灰项，因为原生前缀操作不会选取后代。
- 实窗 axismeld_native_modeling.py --only rename 确认初始范围为选中物体，只有一条空白替换规则。确认后只改选中物体名称，撤销还原。按 RNA 预期传入空动作集合，由 Blender 的 invoke 创建查找替换项。复杂命名、重名、范围变更和插件联动在首版长测 L02、L05 统一核对。

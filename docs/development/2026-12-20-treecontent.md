# 大纲显示菜单直接打开对象内容

Maya 2026 的 others/createOutlinerPanelMenu.mel 第 101–116 行分别切换 Shapes、Assigned Materials。Blender 的 space_outliner.py 在关闭对象内容时禁用了所有子项，即使是“仅对象层级”预设，显示数据也要先回到父开关。本模块接管原显示菜单最后四项，前面的集合、子对象和预设保留。

- 对象内容仍是本大纲的原生开关。Shapes 对应对象数据，Animation Data 对应物体自身的动画分支。Assigned Materials 同时包含物体和数据关联的材质，后者依附于网格、曲线等数据子树。对象数据关闭时该项按尚未完整开启处理。依据为 tree_element_id_object.cc、tree_element_id_mesh.cc 和 outliner_tree.cc 的父节点过滤。
- 子项所需父开关未全开时，用一次操作只打开对象、内容、材质所需的数据分支及目标自身。父项已开则直接复用各自的 RNA 复选框。勾选表示筛选允许显示，不承诺物体有此数据，也不展开树行。
- 其它子筛选保持原值，原先已开的分支会随父项再次可见。关闭子项不回退父项，仍可通过对象内容或仅对象层级恢复简洁显示。只写当前 Maya 视图层大纲，不清空搜索、类型或状态筛选，不改选择、活动项、场景和物体。

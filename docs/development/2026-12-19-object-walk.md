# 物体模式方向键按层级移动选择

依据 [Maya 2026 pickWalk](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/pickWalk.html) 的节点方向语义，上移到直接父级，下移到首个可选直接子级，左右移到同父级的前一或后一项。无父级物体彼此同级，不循环，不使用集合归属、实例路径或名称排序。

沿用 scripts/startup/bl_operators/object.py 的 SelectHierarchy 先收集再更改选择。screen_context.cc 的 selectable_objects 按当前视层 Base 顺序执行 BASE_SELECTABLE，与 object_select.cc 的父级、子级及同级选择边界一致，排除隐藏、禁止选择、局部视图和视图类型过滤外的项。只处理当前三维视区的物体模式。活动项须已选且可选，若它没有目标，整组选区、活动项和当前帧保持不动。

多选时每个可选源各走一步，有效目标去重后替换当前可选选区，活动项跟随原活动物体。不可选或视区外的已有选择不动。按方向一次计算所有目标，避免对每个选中项遍历 children。写入时仅改选择差集，调用原生 select_set 和 view_layer.objects.active。失败恢复已动的选择和活动项，成功以单个 UNDO 操作提交。无持久状态，不修改已有层级命令或键位，按键边界由调度方处理。

待验包括同名不同集合的父子、无父级的同级边界、隐藏与禁止选择、双视区局部视图、多选共父级及一次撤销。

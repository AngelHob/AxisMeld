# Edit · Parent / Unparent Options

Maya 2026 的 others/performParent.mel、parentPreset.mel、performUnparent.mel 以 Preserve Position 默认保留世界变换，取消时使用 parent -r，取消父级使用 -w。Blender 只有单一物体父级，不接多父实例 -add 或删除实例 -rm，不创建聚类补偿组。正文与 P、Shift+P 保持原样。两个选项格只对本次操作生效。

- 设父以活动物体为新父，其余选中项为子。解除时所有选中项回世界。默认沿用 object.parent_set(OBJECT, keep_transform=True) 和 parent_clear(CLEAR_KEEP_TRANSFORM)。保留的是视觉世界矩阵，Blender 可以使用父逆补偿。
- 相对选项保留相对旧父的真实局部矩阵，普通父子关系为 matrix_parent_inverse × matrix_basis，无父级时为 matrix_basis。普通 parent_set 关闭 keep_transform 仍写父逆。依据 object_relations.cc，parent_no_inverse_set(False) 清父逆也会清位置，故在同一操作内恢复原局部变换。解除用 CLEAR 后同样恢复。旧父逆为单位阵时只需恢复位置。不可表示的切变、退化或非有限变换拒绝，不将数值近似当作无损。
- 仅当前 3D 视区的本地物体模式，支持网格和空物体、静态一级层级。新父必须未挂父级，旧父也必须是根；禁止选择嵌套、成环、已经属于目标、实例、绑定、约束、动画、锁定、刚体、增量变换、负或零缩放及跨场景等不安全情况。排除骨架、曲线和晶格，防止原生 CLEAR 删除关联变形器。
- 数量不设固定上限。弹窗预先取得前四个叶子名称和剩余数量，每次绘制只访问这份摘要。菜单只判断上下文和选择关系。打开和提交均全量检查，按场景遍历物体、按 user_map 中实际引用集合遍历直接成员，重复实例集合只查一次，避免逐个物体调用 users_scene 和 users_collection 导致重复全库遍历。
- 打开和确认分别捕获窗口、工作区、视区、场景、视层、活动物体、完整选择与父链、通道和矩阵，不在菜单轮询扫描全场景。弹窗取消不写。仅外层撤销，子操作不单独压栈。确认后复核结果，异常恢复父级、父逆和原通道；异常恢复不完整时保留撤销。Blender 原生层级排序由宿主管理。

待验普通设父、已有父逆的改父和解除、相对非零位置、旋转与非均匀缩放、循环及过期选择、取消、一次撤销和原快捷键，以及超过 16 个叶子、第五项以后锁定或更改选择、跨场景与多集合。按要求未执行。

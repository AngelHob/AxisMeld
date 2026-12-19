# 按类型选择球形投射控制物体

Maya 2026 scripts/startup/defaultRunTimeCommands.mel 11702、11711，createAndAssignBakeSet.mel 与 initPolygonsUI.mel 的 polyOpenBakeSetAE 明确操作 vertexBakeSet 节点及其成员或属性。Blender object_bake_api.cc 的 R_BAKE_TARGET_VERTEX_COLORS 写活动颜色属性。该输出目标无法表示按物体分配的烘焙集设置。保持 AssignNewSet、EditAssignedSet 及原有禁用原因，不改颜色层、材质或烘焙设置。

同一 RTC 表的 1765 行 SelectAllSculptObjects 按 implicitSphere 与 sculpt 取变换，不应选中有雕刻历史、面组或遮罩的网格。Blender rna_modifier.cc 的 CastModifier.object 指定效果中心，MOD_cast.cc 的 sphere_do 使用该控制物体的位置或变换。限定为球形投射控制物体，显示明确名称和范围。不同于 Maya 专用变形节点，不推断控制物体的几何类型。

沿用 Hook 和 Curve 入口的物体模式选择事务。查当前视图层的实际 CAST / SPHERE 引用，包括暂时禁用但仍保有绑定的修改器，最终仅取当前视区可选择的直接目标。重复引用合并，排除未绑定、自指、圆柱、长方体、隐藏及不可选控制对象。无命中保持原选择。原活动物体已符合时保留，否则使用首个可选目标。原菜单与热盒共用 selection.sphere_cast_targets 和同一提示，不增加快捷键。

R3 用例 sphere_cast_targets 关注两棵目录的文字和映射、多重引用、隐藏与锁定、非球形、缺失控制对象、未绑定雕刻数据、空命中和单次撤销。

# 解除所选网格的材质绑定

Maya 2026 defaultRunTimeCommands.mel 把 DeleteAllShadingGroupsAndMaterials 交给 deleteShadingGroupsAndMaterials.mel。原逻辑会重新指派默认着色组并删除材质。这里只实现经过逐项同意的槽引用解除，入口 maya.common.edit.delete_all_by_type.shading_groups_and_materials，命令 edit.detach_selected_materials。保留其他物体的材质、节点、贴图文件、原槽位和面索引。

## 已有能力与限制

当前脚本目录无独立 material_cleanup.py。复用 context_materials._targets 和 _indices 获取真实 DATA 材质槽、单用户网格与面材质索引。Blender rna_object.cc 的 rna_MaterialSlot_material_set 走 BKE_MAT_ASSIGN_EXISTING，material.cc 只替换已有槽的引用并同步用户计数和依赖。采用 slot.material = None，不调用 pop、clear 或删除 ID。

只接受 Maya 主视区物体模式的明确选择。网格及其物体必须可见可选、本地静态、单用户数据，不允许形态键、几何节点或其它修改器、物理、驱动、库覆盖、资产、实例、跨场景或外部用户。保护带动画或驱动的材质和节点树以及不可信材质。

## 明确变更

只在打开和提交时核对反向用户、实际面分配及其它槽。清单最多 32 个非空槽，超限拒绝，原空槽忽略。按页列出物体、槽位、材质与面数，默认全不选，勾选后再显式确认会影响视口和渲染。对同一材质累计本次勾选次数，沿用 clip_unlink 的真实用户数扣除既有假用户规则。已有假用户保留不变，若所有真实引用都会解除且没有保护，清单逐项标识并提供独立的启用假用户授权，默认关闭。变更勾选时撤销旧授权，不授权则整批不执行。引用数不符、额外用户、只读或引用仅来自未知数据时拒绝。

复核来源、选择、槽序、引用、面索引和剩余用户后写入。先为明确授权的最后用户材质加保护，再按原对象与槽号逐一清空，失败逆序恢复原材质，确认真实引用已恢复后再恢复假用户标志。撤销由单个 UNDO 操作器负责，不切换活动物体、槽索引或模式。

# 物体右键的材质属性和赋材质

Maya 2026 的 others/dagMenuProc.mel 第 2798 行把材质属性传给 showSG，随后 buildShaderMenus($object)。startup/buildShaderMenus.mel 第 444–451 行在有选择时清空指定对象，第 342、350 行分别使用当前选择或显式对象，创建时第 639 行捕获选择。故指针命中已选活动网格时，材质属性针对该网格，赋材质覆盖整组选区。未选中预览、面选择、材质模板和插件菜单不扩展。

## 入口

- material_attributes → context.material_attributes。调用本视区 space_axismeld_dock.menu_panel 的 ATTRIBUTE 和已有 attribute_tab 的 MATERIAL 页。沿用布局锁、脱离和令牌检查，不占用固定的属性窗口，不修改材质。共享材质依然是同一个 Blender 数据块。
- assign_new_material.new → context.assign_new_material。命名确认后使用 bpy.data.materials.new 创建一个默认节点材质，多个目标共用它。rna_main_api.cc 的新建路径已提供默认着色器，不借用可能复制 UI 当前材质的 material.new。
- assign_existing_material.data → context.assign_existing_material。弹出可搜索的本文件本地网格材质列表，确认时名称和原 session_uid 必须同时匹配。禁止把输入作为脚本、路径或动态操作器。新增与复用不改变其他材质内容。

## 写入边界

原生热盒负责在菜单打开和派发之间核对指针命中、完整选择、活动项、视图层和数据身份。Python 只接受本视区物体模式。完整视图层中有选中项不可见、非本地可写网格、跨场景共用、网格多用户、无面或对象级材质槽时，赋材质整批禁用。用户确认框标明整物体全部面和对象数。打开至确认核对原视区、模式、选择、对象和数据 UID、材质槽、活动索引、面数及已有逐面材质索引。期间变更拒绝提交。

原生 object.material_slot_assign 只遍历编辑模式选中面。此处直接通过原生 Mesh.materials 追加或复用目标槽，以 FACE 域 material_index 写全体原始面，不切模式、不改选择、不清理旧槽。仅新建一个 UNDO 操作，取消不写入。提交前保留所有原始索引，失败逆序回滚，清理仅限本次新增且已无用户的材质。只作用于基础网格，不保证修改器生成面或修改器覆盖材质的最终显示。

待验多选与混选、跨视区变化、同名重建、空材质槽、活动层与原有多槽保留、大面数、故障回滚、取消、单次撤销重做、锁定或脱离坞站、语言和弹窗释放。编译与实机验收后置。

# 工具架右键附加命令原位排序

Maya 2026 的 Python/Lib/site-packages/maya/app/general/shelfEditorWindow.py 中 moveMenuItem 仅交换当前自定义菜单项和相邻项，不改默认菜单。AxisMeld 的 2026-12-19-shelf-popup.md 已提供四个白名单附加位置，2026-12-20-shelf-edit.md 与 shelf-double-action.md 已覆盖主命令换绑和双击。原下拉框只能逐项重选，交换已满的两行会暂时产生重复命令。

沿用“编辑工具架按钮”对话框与四个下拉框。各行旁加上移、下移、移除图标，采用 Blender UILayout.prop_enum 与 Operator.check，仅在本次对话框草稿内交换相邻有效命令，跳过空位。上、下边界及空行按可用性禁用。移除后将余下项按原序排紧。下拉框原“无”操作仍可留空位。重复项和与新主命令冲突的行标红，提交时继续由原有 _ALLOWED 与 shelf_config.with_popup 复核。切换主命令时允许把旧主命令重新选为附加项；保留已发生冲突的草稿可见，绝不自动删除。

只改 space_axismeld_shelf.py。草稿排序不执行右键命令，不重写配置，不注册新操作器。应用时沿用工具架代次、槽身份与活动页检查，_save 原子写入并保留一次编辑撤回，取消不保存。固定白名单、管理项次序、双击、外观、分隔符、跨页拖放、整页复制与导入导出版本不变。

# R55 · 三维热盒 UV 固定菜单授权

三维空格热盒在 modeling 的直接子菜单 modeling.uv 展开 Maya 原位置列表。正文后缀来自 workflows/uv.py 的 VIEWPORT_ACTIONS 及首行 uv_editor。仅 automatic、camera_based、contour_stretch、normal_based、cylindrical、planar、spherical、auto_seams、merge_uvs、3d_cut_and_sew_uv_tool、3d_grab_uv_tool 有独立选项。

原生快照解析器用一份静态表核对行名、命令、深度与父级。正文须是第三层 maya.modeling.uv.<后缀> 对应 hotbox_uv.<后缀>。选项必须是同一正文唯一的第四层叶，ID 与命令均追加 .options。无选项的正文不能带子项。原始分隔线和未接通的灰行仍按通用规则解析。上下文暂不可用的命令可设 enabled=false。不得将此命名空间加入通用命令集合、最近命令、右键或工具菜单。

普通提交的 hotbox_command_closes 仅豁免少量视图动作。这些新命令随普通路径先退出热盒，再交 AXISMELD_OT_hotbox_dispatch，由 Python 复核可用性及实际执行。保留原有手势释放保护，不改 UV 操作、专业菜单、生成表或面域右键分发。

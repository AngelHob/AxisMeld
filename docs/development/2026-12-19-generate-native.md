# R63 · 空格热盒 Generate 固定命令

参照 maya_menu_reference.py 的 modeling.generate、AXM_maya_menu_reference.hh 的原始指示器及 R55 的 UV 子树授权。只接受 modeling 根下第二层的 Generate 列表。子树各层按 maya.modeling.generate.* 的原始父路径限定。未适配条目沿用现有 disabled、空命令、说明及禁用选项格。不会给按钮名、最近命令或通用命令表添加前缀授权。

第三层只允许 paint_effects_tool、get_brush、template_brush_settings、paint_on_paintable_objects、paint_on_view_plane、flip_tube_direction。两种绘制位置保留 radio。仅 paint_effects_tool 有一个 .options 子格，其执行要求正文已绑定。curve_utilities 下的 simplify_stroke_path_curves、transfer_all_strokes_to_new_object 必须在原列表第四层。每条命令都必须等于原始节点 ID 去掉 maya.modeling.，候选集合为原生权限上限，Python 仅为已完成适配的行发出命令。

提交限制在有来源上下文的普通热盒命令。沿用 hotbox_command_closes 的默认关闭路径，先 cleanup，再交 AXISMELD_OT_hotbox_dispatch，并保留松键保护。绘制工具、设置和资产窗口在松键后复核再打开。现有笔画编辑和放置切换在已确认的源视区同步执行。工具伴随菜单不能重入这些动作。保留其它命令、生成表、图标与 UV 路径。

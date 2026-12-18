# 状态行快速选择与快速重命名

以 a1c0c9e114f 为基线。入口 quick_names.apply(context, mode, text) 在已复核身份的来源 VIEW_3D/WINDOW 内运行，返回 (changed, english, 中文)。None 表示命中但无变化，应清空输入而不推撤销。False 表示拒绝，保留草稿。主操作器持有输入时选区快照和唯一撤销步骤，后端不发操作器、不切模式、不排序场景。

Maya 2026 的 statusLine.mel 第 2113–2121、2144–2186 行支持空格转下划线和 * ?，无通配符的同名对象也全部匹配。renameSelectionList.mel 第 77–107、139–219 行对只读和层级命名的处理依赖 Maya DAG。Blender 以全局对象数据块为单位，不假设 DAG 路径或选择时序。其 object.select_pattern 可解析字符类，且会先取消选择。这里沿用 fnmatchcase 并转义左方括号，先算完整目标，再调用原生 select_set 与 view_layer.objects.active。可选域服从 screen_context.cc 的 BASE_SELECTABLE（视层、局部视图、可见和选择过滤）。仅替换域内选择，未匹配不动，优先保留仍命中的活动项。

重命名限定本视区全部已选对象均可选、可编辑且无链接或库覆盖。允许 Unicode 标识符，ASCII 空格改为下划线。活动对象优先，其他对象保持视层顺序。Panel → Panel、Panel1、Panel2；Panel09 → Panel09、Panel10。父子也按此规则，单选用输入本名。不改网格数据名，跨场景共享同一 Object 仍共用其名称。逐项检查 UTF-8 不超过 255 字节（DNA_ID.h 的 MAX_ID_NAME 减 ID 前缀和结尾零）。任何其他对象占名均拒绝，包括隐藏对象及组内换名冲突。使用 rna_ID_name_set 的 RenameExistingNever，写后比对，失败反向复原。极端恢复失败必须如实返回仍有变化，供上层保留撤销。

定向验收可用 A[1] 与 A1、大小写、不可选及隐藏同名、无命中，中文和编号补零、末项超长、占名、链接混选、重复提交及单步撤销。无字符串执行，无系统设置写入。

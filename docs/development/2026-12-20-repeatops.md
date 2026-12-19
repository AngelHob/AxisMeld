# 从最近命令在当前选区重新设置参数

Maya 2026 startup/buildEditMenu.mel 的 RepeatLast 和 RecentCommandsWindow 是相邻的独立入口。AxisMeld 的 2026-12-18-edit-repeat、2026-12-18-recent-commands-list 已区分原生 G、重复历史、调整上次操作和最近热盒命令。screen_ops.cc 的 repeat_last_exec 重用历史操作器，执行后也可能返回 CANCELLED。绝不据此重试，或先执行再弹参数框。

顶栏编辑菜单的最近命令列表目前只能直接重放。对当前网格编辑模式下已有可重放正文、且具备明确 mesh_parameters 对话框的行提供独立齿轮。保留原顺序与正文。用菜单说明和提示表明齿轮在当前选区重新执行，从选项页默认参数开始，确认前不写入。此前的操作与选择不从历史还原。原生 G、调整上次操作、热盒最近命令和重复历史不变。

菜单绘制和执行都从正文 ID 及固定 mesh_parameter_entries 映射派生，不接受外部选项字符串。校验原槽位、命令、原视区、正文可用性、编辑模式、操作器身份、参数页的 body 配对和禁止重放标志。借用相同分发中的 INVOKE 及原有确认和选区签名，不增加可重放项，不在打开参数时改历史。

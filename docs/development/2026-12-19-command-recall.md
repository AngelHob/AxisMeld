# 编辑菜单中显示将重复的原生操作

本机 Maya 2026 startup/buildEditMenu.mel 86–94 按 repeatLast 的首个名称更新菜单。AxisMeld 的 G、主菜单 edit.repeat_last 和热盒 edit.repeat_native 已共用 screen.repeat_last；最近命令列表只保存安全的热盒命令 ID。保留两类历史和所有原生搜索、工具架投放、快捷键及用户改键。只在现有两个“重复”菜单行附上可确认的动作名。

screen_ops.cc 的 repeat_last_exec 从 WindowManager.runtime.operators 尾部回溯，取首个 REGISTER 且不依赖光标的操作。rna_wm.cc 的 WindowManager.operators 来自相同链表；rna_Operator_refine 区分原生操作和 Python 扩展。菜单共用只读查询，遇到 Python 类型立即停止。仅将命中目标的固定原生 ID 映射到中英文短标签，遇到不认识的目标保持原文，绝不越过它显示更早的动作。无历史、类型不可用或 RNA 读取失败同样回退。只读类型选项和标识，不取调用参数、用户对象、路径、报告、插件名称、脚本或动态文案，不建立新记录。

结果为菜单打开时的原生历史提示。实际执行仍按点击时原生历史决定，无自建重放或额外执行，原可用性与安全限制不变。待验直接快捷键和菜单执行变换、常用建模、依赖光标和未知操作、加载新文件、双窗、中文热盒宽度与容量、工具架拖入和最近列表不变。按要求暂缓验证。

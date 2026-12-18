# 空格热盒的编辑历史与搜索

热盒 common.edit 的 Undo、Redo、CutSelected、CopySelected、PasteSelected 已由 M3 绑定，RepeatLast 与 Recent Commands List 分别走原生重复与受限会话记录。保持现状。顶部 menubar_catalog.NATIVE_GROUPS 另有 History 和 Search 两组。只在空格热盒的 Edit 原有最近命令之后插入对应两个子菜单，取用相同固定标题，保留已有工具架和 Blender 扩展中的调参命令。

只允许五个固定动作。撤销历史由 wm.call_menu 指定 TOPBAR_MT_undo_history，避免携带上次历史步号。调整上次操作和重复历史只按 INVOKE_DEFAULT 打开原生交互，不带索引，不因返回 CANCELLED 或 INTERFACE 重试。搜索使用原生菜单搜索和操作器搜索，后者沿用开发者选项。热盒不提取或持久化真实历史内容、参数或文本，不登记最近命令，不改变撤销栈。用户后续在原生窗口内确认的操作由 Blender 管理。

Python 和 C++ 都限制分组父级、叶子和命令 ID。共用原有关闭策略和 _after_hotbox_release，待鼠标及空格释放、来源窗口与视图仍有效且没有其他模态后再检查预设与原生 poll。保持 File、按住 A 的历史菜单和所有快捷键不变。

待验两种释放顺序、切窗中断、空历史、开发者开关、调参及重复各执行一次、撤销步数与菜单快照容量。仅开发，尚无实测结论。

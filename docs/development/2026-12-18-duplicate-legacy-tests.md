# Ctrl+D 改为复制整个物体后的组件测试

编辑网格的 Ctrl+D 由 axismeld_edit_object_window.py --shortcut 单独检验。下列四个旧用例依赖的是同一网格内原位复制，改为在原视窗 WINDOW 上下文执行 bpy.ops.axismeld.command('EXEC_DEFAULT', True, command='mesh.duplicate_components')。命令层不自建撤销记录，保留子操作器的撤销归属及原有等待帧。找不到命令时测试直接失败，不回落至原生网格操作。此处不证明菜单点击或快捷键命中。

- axismeld_edit_duplicate_window.py 两处，保留 23 阶段、移动宏取消与确认、同一网格不同目录和原件身份。首轮日志改记命令名。--observe 取三阶段观察，旧程序的原键位边界留在对应旧版脚本。
- axismeld_dense_focus_window.py 保留视窗焦点、10 万点网格、文本撤销重做及视窗网格撤销重做。
- axismeld_face_bookmark_directories.py --case window 和附加 --shared 两种，覆盖普通组、未命中面、仅书签三次复制。tools/axismeld/check_isolation.py 的 directories-window、directories-window-shared 要用更新后的脚本重新取哈希。data 与 copies 不改。
- axismeld_plugin_menu.py --only history-zh --looptools 原本地包。保留光标归位、真实 LoopTools 展平与两次撤销、两次重做。记录命令来源，不再标为 D 键。

四项均沿用 --blender、--output 新目录和 --fixtures tests/python，串行执行。物体模式 axismeld_duplicate_keys.py 和 axismeld_modeling_events.py、Maya 对照保持不变。旧发行版的 selection-acceptance.md 是当时语义记录，不作为新包的按键判据。开发版私有窗口已通过 23 阶段、10 万点、单用户与共享目录、LoopTools 4.7.7 的 history-zh。安装包另验。


脚本调用要给出 `'EXEC_DEFAULT', True`。第一次只传上下文参数时，WM_operator_call_py 对 Python 调用提高 op_undo_depth，阻断了内层的原生撤销记录，导致一次撤销越过准备好的 4 点选择，回到更早的 1 点选择。手点菜单和键盘输入不提高这个深度。修正测试调用才能核对与用户操作一致的撤销边界，原有断言不变。

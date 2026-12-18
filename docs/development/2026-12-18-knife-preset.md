# 多切割复制后从常规切换至建模标准再返回

主仓 axismeld_knife_workspace.py 使用 workspace.duplicate 和 choose_workspace。顶部预设菜单 space_axismeld_workspaces.py:585、603–612 将 PRESET 和目标键交给 axismeld.workspace_profile，既有工程工作区切换未覆盖其 _instance、_restore、_schedule 和 _finish。新的私有桌面夹具复用刀具真实输入和几何证明，不新建项目副本，不读个人布局。仅在确认 CONFIG 指向输出根的 user/config 且无用户启动文件后运行。顶栏的工作区切换通过菜单相同的 INVOKE_DEFAULT 操作器与参数触发，不向活动刀具盲发菜单坐标点击。此测试不证明鼠标可以打开顶栏菜单。

- fresh 从真实 Maya 常规预设开始，首次打开建模标准在三点预览和 Ctrl+D 后，核对新生成的预设身份。cached 另在预览前往返一次，第二次必须重用相同布局。两者都拒绝个人布局、临时画面或额外窗口。
- 先确认单一原件、原活动四边面、三点预览和独立完整副本。通过预设操作器先到 MODELING，再到 GENERAL。等待定时切换完成、当前预设正确、布局连续稳定，且目标三维视区确有 POST_PIXEL。记录项目 ID、网格、模态列表、视区指针、撤销栈、菜单和截图。
- 保守停止。只有原始工作区、屏幕、视区、区域与 RegionView3D 仍为同一实例，原场景和编辑指针、BMesh、依赖图、刀具操作器、投影与历史均未变化时才在常规发 Q。检查原生 modal_operators 与 undo/redo/history 均符合仍在预览的约束。不在建模布局发送任何刀具输入。危险或超时停止并由私有进程退出，禁止通过额外键盘、强制切工具、关闭窗口等操作恢复。
- Q 应仅切原件，副本无新增顶点、UID 不变，刀具退出、选择按既有复制交接约定清空。仅在历史增加一个可见步骤且全局撤销可用后撤销一次，核对精确恢复锚点和原件。图形仍需由主线程运行，任何缺失的阶段都不会被当成通过。

以 --blender 指向待测宿主，--fixtures 指向主树 tests/python，--output 指向全新目录，--case 取 fresh 或 cached。

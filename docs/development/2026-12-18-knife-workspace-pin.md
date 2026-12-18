# 固定到另一场景的单视图工作区

原生 WorkSpace.use_pin_scene 在 rna_workspace.cc 中是可写布尔值。Window.scene 经 rna_wm.cc 的 rna_Window_scene_update 调用 WM_window_set_active_scene。workspace_edit.cc 的 workspace_exit 在离开钉住的工作区时记住当前 Scene，workspace_scene_pinning_update 在换页之后激活它。当前 Knife 在工作区交接期只能核对交接前窗口的场景与视层，必须在改变视区前判定后续是否还要换场景。

仅在私有桌面空工程准备一对各含一个普通 3D 视图、工作区物体模式相同的 Maya 工作区。源页不固定场景，复制目标页后打开原生 use_pin_scene，并把窗口切到新建空场景 B。此后只通过菜单使用的 axismeld.choose_workspace 往返。同一窗口必须自动回到原场景 A，再在 A 编辑模式下验证切到 B 和返回 A。按窗口、场景、视层、区域身份和对象集合判定。不可设置、没有真实换景、原件退出编辑或选区改变均为预检失败，停止发键。

预检之后，A 在四边面三次落刀、Ctrl+D 保留未切副本。向 B 发出同一菜单动作，跨过工作区恢复重试窗口观察。只允许 A 的原视图、原模态、场景与视层持续不变，若发生误切换立即停止，不再投递键或访问旧编辑数据。Q 应只切 A 原件，保留未切副本，并有一个可见历史步。再通过同一入口确认空场景 B 可达、无意外物体，返回 A 几何和历史均保留。此用例不测双视图区歧义、直接在持刀时修改 Window.scene 或跨系统窗口。

运行 python -I -B -X utf8 axismeld_knife_workspace_pin.py --blender <候选> --fixtures <主仓 tests/python> --output <全新目录>。progress.jsonl 记录原生切页实际场景和预检结果，history.jsonl 与 states.jsonl 记录 A 上的编辑证据。缺少 PIN_PREFLIGHT_OK、完整阶段、正常退出或干净运行均不通过。

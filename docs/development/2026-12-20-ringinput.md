# 插入循环边的临时边流与当前工具菜单

沿用 R336 的唯一无修饰左键宏和原生回退。仅在原工具键图中可放置且未占用 Shift 左键时，增加 mesh.loopcut 的 Shift+LEFTMOUSE PRESS，仍只传 axismeld_place=True。对其它事件阶段、禁用条目和通配修饰同样保守让位。原生调用按实时 Shift 处理本次边流，不通过 Python 修改常驻开关。保留普通左键、Ctrl+R、中键及其原有命令。

当前工具菜单沿用 context.tool_hotbox 的 Ctrl+Shift+右键及其用户绑定。仅在 Maya 网格编辑工具 builtin.loop_cut 上将 tools.loopcut 交给原生 direct_context 分支，同 tools.knife 一样免发普通快照，不直接启动工具。其它工具环及转换菜单保持原快照路径。

工具栏和侧栏复用 MESH_OT_loopcut 的环数。侧栏仅在 RELATIVE / EQUAL 单环显示边流与强度，常驻边流关闭时仍能为临时操作设置强度。MULTIPLE 单环也只放在中点。非 SLIDE 环数超过原生 SUBD_CUTS_MAX 的 500 时提示减少环数或使用原生滑移，不静默改用户设置；实际拒绝超限由 C++ 统一处理。

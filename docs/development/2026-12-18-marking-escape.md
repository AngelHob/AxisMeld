# Esc 取消后的第二次手势

基线 35fdb5bdbbd，view3d_axismeld_hotbox.cc SHA256 01DEAF3CEBA073D15D26447E5E80971254C5B4DDBCA7E965541A1ED73C792334。

旧环上移至边模式，按下 Esc 取消，保持 Esc 按下先松开右键。释放保护此时只需收回右键。重新按右键打开组件环并移向面模式，此时才松 Esc。第二环应保留到自己收到右键释放。另测 W 工具键先于上次 Esc 抬起，继续按住 W 应保有工具菜单会话。对照在打开新环前松 Esc。新鲜 Esc 仍立即取消，并检查右键释放后无残留。

依据为 invoke 1310–1315 不拒绝非修饰键 Esc 余键状态，release guard 164–190 仅收原触发键及已持有鼠标。modal 1879 对新环收到的任意 Esc 事件关闭，单改为判断 PRESS 还会在 tool_modal 1787–1795 被当成外来输入关闭。组件夹具 145–148 在释放右键前已松 Esc，工具交接重叠仅覆盖旧工具键的释放保护。此前方向、列表、边角与停留的纯几何测试不能证明两次模态间的事件顺序。

第一版设计只涵盖组件环和四种工具会话。保留失焦、来源变化、修饰键不匹配和 Esc 自身绑定的旧处理。有效新会话只消费前一次 Esc 的 RELEASE，避免误送给底层工具。新的 Esc PRESS 仍按旧路径取消。提供独立窗口测试，保留所有 PRESS，包括系统标记为自动重复的按下。

复用私有桌面启动和图像判据，首轮先用正常 Esc 顺序取消，再用右键西向切点。第二轮先松右键并重新划向南侧，最后松 Esc，应切面。第三轮右键取消后先按 W 再松 Esc，W 会话应保留至自己松开。每步记录选择、命令、按键与模态状态。旧版预期第二轮出现保护器。

    python -I -B -X utf8 tests/python/axismeld_marking_escape.py --blender EXE --fixtures MAIN/tests/python --output NEW

## 旧版实窗证据

主线程 before01/events.jsonl 在同一坐标 [690,462] 松旧 Esc 前是 VIEW3D_OT_axismeld_hotbox，second-after-old-release 变为 VIEW3D_OT_axismeld_hotbox_release_guard。随后 second-released 没有残留，但命令仍只有 selection.vertex_mode，选择掩码仍为点。该轮按失败停在第二组，未运行 W 对照。候选按同样顺序单独验收。

## 共用取消规则

按键的 RELEASE 属于上一次按键顺序。所有环形菜单共用同一个 modal()，切换到主热盒或 Shift＋右键建模环也可能先打开再收到上一次的释放。先单测这两种会话，覆盖常规键盘入口和带修饰键入口。新会话打开后松旧 Esc，应保留会话。立即再次按 Esc，此时才进入释放保护，松开自己的触发键后清空，不改变选择、拓扑或视窗布局。

按事件判定，避免按根菜单 ID 枚举分支。只有 Esc 不是启动键、修饰键仍匹配、绘制和来源有效、空白右键或创建环的空选条件仍满足时，才忽略单独到达的 Esc 释放。沿用历史命令的上下文失效检查，失焦优先清理。所有 Esc 按下照常取消。

    python -I -B -X utf8 tests/python/axismeld_marking_escape.py --other-gestures --blender EXE --fixtures MAIN/tests/python --output NEW

基线 35fdb5b 的 `spaceshift01/events.jsonl` 中，main-armed 和 modeling-armed 都是主热盒操作器，在各自的 old-release 记录中已错误退回按键保护器。该轮两个场景都在关闭后验证了选择、几何及区域布局，再合并报告失败。

## 实测

084430f29aa9 的两组私有窗口检查均通过。组件环正常选点，松开旧 Esc 后仍能切面。W 保留到自身释放并激活移动。主热盒与带 Shift 的建模环均留到新按下 Esc 才取消，保护器在释放启动键后清空。

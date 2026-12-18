# 刀具局部回退与全局历史隔离

Maya 预设 runtime.py:44–46 继承 industry_compatible_data.py 的 Knife Tool Modal Map，UNDO 是 Ctrl+Z 按下。先读取当前进程合并后的用户模态键表，记录实际 UNDO 绑定，要求 Ctrl+Z 无冲突。editmesh_knife.cc:2392 为离散刀线建帧，3950 的 knifetool_undo 逐帧回退，4580 的空栈分支会直接结束刀具。目标是确认全局历史保护不会吞掉有帧时的本地动作。

私有桌面选择待切四边面。A=(-2,0)、B=(0,0.55)、C=(0.85,-0.85)、D=(2,-1.1) 依次点按并释放，留两段偏离目标的真实预览。Ctrl+D 后在持刀窗口按两次 Ctrl+Z。第一次应撤 D，第二次撤 C。两次动作后刀具必须仍活动，未切副本、原件几何与选择、撤销步和活动索引完全不动。前后各保留截图。随后在 E=(2,0) 落点并 Q。仅 A、B、E 展开为两张五边面，C 和 D 都不能残留。此处按最终有向面环与坐标判定退回的位置，未通过 Python 直接读取刀具内部临时点。只要局部撤销无效、整体退出或撤回过多就无法形成预期折线。

Q 后选择应清空，父级历史仅多一个可见步，Ctrl+Z 一次消除切割与副本，Ctrl+Y 一次恢复。记录 history.jsonl、states.jsonl、bindings.json、截图和进程回执。脚本拒绝未提供全局恢复保护的版本，不对旧件直接触发可能释放编辑数据的恢复。此项不覆盖改键、按住拖切和空栈退出策略。

运行 python -I -B -X utf8 axismeld_knife_segment_undo.py --blender <程序> --fixtures <主仓 tests/python> --helpers <包含 axismeld_knife_duplicate_handoff.py 的目录> --output <新目录>。

# 独显会话过期与第二次 Ctrl+D

wm_event_tool_handoff 的 Handle 已将复制按键翻译成刀具内部动作。已有一份副本时，过期会话会经 knife_cancel_changed_isolation 和 knife_discard_stroke 返回 FINISHED 以保留并记录第一份副本。若 wm_handler_operator_call 把 Handle 的 FINISHED 也当作普通切工具的 PASS_THROUGH，原始 D 可能再进入 Mesh 键表。只需让 Handle 的完成路径消费原始键，保留既有 FINISHED 栈和 Confirm、Discard 的派发规则。

在私有桌面启动单窗口。用现有四边面加三角面场景，Ctrl+1 确认仅面 0 独显，Ctrl+Shift+X 三次落点，移动到下边预览并 Ctrl+D。核实原件未切、完整独立副本只出现一次，Knife 仍在。真实键表要求 Mesh 的 Ctrl+D 为 edit.duplicate 且无同键刀具模态覆盖。

仅在此时安装无撤销、无键表、无阻塞的优先级观察器，验证 Knife 仍在。同一计时器回调中先 axismeld_restore_faces((0,))，再立即以原像素投递单个 D PRESS、ctrl=True，不发送 Ctrl 按下或鼠标移动。观察器只记录第一件事件并取消自身、透传原始事件，不发任何命令。比较 event_simulate 返回的事件与实际观察事件的身份、键值和坐标，确认当时 Knife 仍在、面集合相同、会话号已变。若事件先后无法确认则不通过。保留原始输入、警告、窗口模态、独显会话、几何和历史。次键结束时必须出现原生独显变化警告，刀具已退出，原选区与第一份副本均未改动，全局历史仅多一步。出现额外物体即为失败。此项不测试重启、关窗、取消键或系统级输入。

运行 python -I -B -X utf8 axismeld_knife_duplicate_replay.py --blender <候选> --fixtures <仓库 tests/python> --output <全新目录>。检查 result.json 的 ordered、warning、outcome 和 passed，并查看 inputs.jsonl、states.jsonl、scope.jsonl、events.log。


replay33 记录到 sameEvent、sameRegion、REPLAY_ORDER_VERIFIED 和隔离变更警告，操作结束后却出现第三个物体。原因是刀具为了保留第一份副本返回 FINISHED，窗口系统将这次本应由刀具独自处理的键又传给 Mesh 键表。仅对交给模态操作内部的 Handle 动作禁止重放。普通确认或取消预览后仍需分派给下一个工具的键位保持原规则。

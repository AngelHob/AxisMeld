# 跨窗口撤销与活动刀具

## 风险与取证范围

close01 关窗前后副本均在，子窗消失，刀具已不在窗口列表，但活动撤销步仍是 Before child knife copy。之前只有内部 MemFile 与 Original。实际撤销在 readfile.cc:2945 遍历禁用撤销的 ID 依赖时经 scene.cc:947 的 base.object 到 readfile.cc:2230 触发访问异常。现有记录无法确认该对象是哪一个，不能将崩溃直接归因于刀具回调。

本场景保留两窗，不触发关窗或重现上述异常。在同一个窗口管理器内，撤销栈由两个窗口共享。ed_undo.cc 的 ed_undo_is_init_and_screenactive_poll 经 screen_ops.cc:142 只确认当前窗口和屏幕存在，撤销及重做各自再看相邻步，历史跳转也使用该共用条件。editmesh_undo.cc:1065 在恢复时释放旧编辑数据。editmesh_knife.cc 的 objects_info、looptris 及预览引用依赖原有网格，而非独显时 knife_isolation_current 会直接成功。应在恢复前拒绝仍有活动 Knife 的全局撤销、重做及历史跳转。检查 wm->windows 各窗口 WM_operator_find_modal_by_type，沿用 Knife 自身的局部撤销。不得把当前窗口有无模态等同于整个工程可安全恢复。

## 两个判据

1. 在私有桌面创建共享工程、场景及视层的父子窗口。用已选四边面建立锚点，取消选择后另存一条编辑步，再从父窗口撤回到锚点。父窗必须实际有可撤销和可重做的记录，三项 poll 都能通过。子窗真实激活 Knife 落三点并移到预览位置。默认在 Ctrl+D 之后探测，--case preview 在复制前探测，--case both 检查两处。父窗本身无模态，三个原生 poll 应拒绝。只有确认安全才向父窗投递 Ctrl+Z、Ctrl+Y，逐次验证两窗模态、栈、身份、选择和几何不变。旧件若放行则记录失败，避免主动触发不安全的全局恢复。
2. 子窗 Q 后两窗均无活动刀具。原件按落点切割，副本完整，早先的重做分支已替换。相同父窗口相同键位现在必须实际撤销到唯一锚点，再重做回已切原件与未切副本。由此排除空键、永久封锁、双重入栈和副本丢失。现版 Q 提交含副本的刀线会清空组件选择，使用 --clear-after 核对。

运行 python -I -B -X utf8 axismeld_knife_duplicate_sibling.py --blender <程序> --fixtures <主仓 tests/python> --helpers tests/python --output <新目录> --case both --clear-after。history.jsonl 包含窗口、原生 poll、实际撤销步与内部子步，states.jsonl 包含几何与选择，events.log、result.json 记录命令阶段与进程结果。本例不检测脚本直接调用内部 BKE 接口、其它模态、跨工程或物理键盘。

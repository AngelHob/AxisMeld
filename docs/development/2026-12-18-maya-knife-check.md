# Multi-Cut 复制与撤销离线复核

只读自有的 Maya 观察目录，使用 Python 标准库，不调用 Maya。执行 python -I -B -X utf8 axismeld_maya_knife_check.py <hover01目录>，可在同一命令追加其他输入，逐个输出 JSON。默认只接受直接 Ctrl+D 再 Q 的证据。--expect control 单独验证先 Q 后 Ctrl+D 的假设，预期两份切后网格，先撤副本再撤原件切割；未据此宣称实测过控制组。

1. 用 result.json、progress.json 和 events.jsonl 核实顺序、命令、截图和投递证据。旧 direct02、direct03 三次 SlicePoint 明确拒绝。testHits 报告实测，不把无 QtTest 命中作为切割的必要条件。截图按文件摘要核实，允许预览和复制重叠时像素相同。
2. 按 transform 和 shape 两个 UUID 区分用户网格，排除真实 intermediate，禁止共享身份。按世界坐标唯一匹配，旧点误差最多 0.00001，新增点最多 0.025，重建无向边和同向面环，仅允许环起点变化。核对两次 Ctrl+D 快照中的初始拓扑、Q 后原件五边面两张和原三角面、副本原始几何、一次 Ctrl+Z 后恢复原选择和拓扑且撤销队列为空。只证明这次序列的一步恢复，无法据此解释 Maya 内部撤销块实现。
3. 独立核对 launcher.json、退出日志和弹窗。没有成功退出凭据、超时、校验弹窗或启动异常均为进程无效。单目录返回码 0 要求两项都过，2 表示操作证据成立但进程无效，1 表示证据不成立。多目录时 1 优先。不会关闭窗口或替用户处理任何提示。内部摘要只证明文件相互一致，不提供来源认证。

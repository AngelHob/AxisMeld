# 多切割与物体复制连续历史验收

只启动一个离线私有桌面 GUI，初始化四边面与无关三角面一次。用 axismeld_knife_duplicate_handoff 校验真实顶点、边、面环、活动面和选区，复用 axismeld_knife_workspace 记录原生历史。期间不重载、不调用脚本清场、不修复状态。采用主仓 check_isolation.exclusive 互斥，拒绝同会话的另一份同类验收。此互斥不能约束未使用它的独立程序，调度仍须与其它图形任务串行。

1. 以选中四边面的编辑状态为锚点。奇数轮 Q 只切原件并清空选择，偶数轮 Esc 保留未切原件与原选择。每三轮在同一刀线连按两次 Ctrl+D，其余一次。每次三个点都真实单击，工具已为刀具时不再切换，模态尚未结束不继续。
2. 各次复制前后原件和已有副本不变。只有结束时才新增一个可见历史步。每轮 Ctrl+Z 一次恢复原始选区和唯一原件。第 1、3、6 轮及其六轮周期的对应轮另按 Ctrl+Y 重放，再 Ctrl+Z。下一轮从上次撤销处创建分支，核对旧副本身份未被复用、旧重做被截断，无多余可见历史和对象。全程核对 bpy.data 的全部物体、网格，包含未链接项。
3. events.log、states.jsonl、history.jsonl 和 rounds.jsonl 持续记录。每轮最终一次撤销后采样本进程私有提交、工作集和句柄。耗时包含模拟事件和稳定等待。趋势只供诊断，不能把缓存增长直接视为泄漏。多轮历史、身份或退出异常立即失败，保留已完成轮，无自动重试。
4. --rounds 接受正整数，默认 6 轮覆盖全部组合，建议长档 120 轮。少于六轮仅覆盖发生的分支。运行目录必须全新，--fixtures 指主仓 tests/python。验证重做指真实 Ctrl+Y，不覆盖宿主进程重开、工作区切换、图形驱动稳定性或撤销位移。

    python -I -B -X utf8 tests/python/axismeld_knife_soak.py --blender <AxisMeld.exe> --fixtures <主仓tests/python> --output <全新目录> --rounds 6

# 稀疏复制期间替换边标签

沿用 axismeld_sparse_guard.py 的十万点两四边面和 Artist 三域。原脚本在模块顶层直接运行旧用例，不能直接导入。只从指定夹具文件提取 setup、check_records 等列明的函数定义，不执行旧驱动，记录其 SHA-256。每例重置工厂场景，串行调用真实 mesh.duplicate。

1. before 在复制前将旧边层用普通 .new 按原名原值重建。不得生成计划，第一次 finish 内直接完整提交。
2. planned 在真实 finish 已生成更新计划但尚未返回 C++ 时重建计划中的边层。不得进入 confirm，重试前逐字节核对三域仍是复制继承状态。
3. tentative 在进入 confirm 时先证明更新已按计划写入。用暂写后的新值重建同名边层，再调用真实 confirm，必须返回整数 0。重试前边层保留新值，点、面恢复继承值，目录保持不变。

每例都要求完整提交恰好一次，三组逻辑令牌不变，新物理键和旧层不相交，唯一未被引用的追踪格式属性是用户重建的边层。按 Artist 检查成员和实际回选的原件与副本。复用夹具、替换值、计划和回调顺序均有回执。检测不到确认调用只能证明回调边界状态，不能证明两个观察点之间从未短暂写入。

命令为 python -I -B -X utf8 axismeld_sparse_user.py --blender <exe> --fixtures <主树 tests/python> --output <新目录> [--case before|planned|tentative]。仅验证复制过程，不涉及保存重开。

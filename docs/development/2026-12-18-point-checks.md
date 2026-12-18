# 编辑点集的串行验收

python -I -B -X utf8 tools/axismeld/check_isolation.py --group points --blender <程序> --output <新目录> --fixtures <主仓 tests/python>

保留原默认快速组、串行锁、独立桌面和首错停止。--only 可按名称任选去重。--all 由 51 项增至 56 项，以下五项独立调度。百万点编辑和性能诊断另行运行。边界探针仍按原契约检查百万及百万零一点。

1. point-selection 执行 both。数据进程检查隐藏、乱序和边界，窗口进程检查首次创建、复用同层以及各自的撤销重做。
2. point-core 和 point-bounds 各启动一次 new_point_layer。顶层检查 passed 和程序、脚本 SHA-256，process 内检查采样、退出码和前台状态。对照独立 checks.json 的拒绝计数、回滚和向量摘要。
3. recall-points 对照十个步骤的状态、部分选取写入与拒绝原因。两件网格写入顺序按实际点数区分。
4. dense-edit 只选十万点。核对成员摘要、拒绝原因、重排和细分后重开相等、1200012 字节的派生点读取、存档和 summary.json。检查操作计时存在且有效，不设耗时门槛。

所有进程还要通过对应日志完成标记、正常退出与错误检查。旧 point-core01 和 point-bounds01 缺 binary，edit-after01 缺 descendant_bytes，不能回填成通过记录。离线用 python -I -B -X utf8 tests/python/axismeld_check_isolation_test.py --fixtures <主仓 tests/python> 检查分发与错误拦截。

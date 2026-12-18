# M125 合并发布验收

沿用独显验收的 Windows 会话互斥、私有桌面、串行执行、新输出目录、单项失败即停与进度记录。默认四项不变。原有 41 项原序保留在 isolation 组。新增 join 组五项，--all 依次执行两组，共 46 项。--only 继续支持按单项指定并按首次出现去重。--group、--only、--all 互斥。--list 可与其中一个选择器配合，不运行宿主。

| 项目 | 真实回执要求 |
|---|---|
| join-members | 只接受候选模式和四阶段无失败记录 |
| join-external | 同一脚本以 both 执行 external 和 collision，分别核对五阶段及保存文件摘要 |
| join-history | 需要正反两次合并路径及撤销重做，按顺序核对八阶段 |
| join-limits | 调用 all，检查八例及其预检分支，包括 damaged-prefix。预检按预期拒绝是该用例的成功条件，宿主进程仍应正常退出 |
| join-scale | 64 块，每块一列。检查实际规模、辅助夹具摘要、移交阶段、合并后与重开后的内容及文件摘要。大规模压力测试另行安排 |

原有二进制和脚本摘要、监控采样、前台次数、退出码和子项结果检查全部保留。合并组还核对各进程 events.log、宿主状态文件和总回执。汇总不得接受部分 cases、缺失运行、基线或未重开的测量。旧文件仅供离线对照，不提供导入旧结果替代新运行的入口。

在主树整合后运行以下命令。使用独立副本时另传 --fixtures 指向主树 tests/python。每轮使用程序目录以外的新输出目录。

```powershell
$check = 'tools/axismeld/check_isolation.py'
python -I -B -X utf8 tests/python/axismeld_check_isolation_test.py
python -I -B -X utf8 $check --list --group join
python -I -B -X utf8 $check --blender $exe --output $join --group join
python -I -B -X utf8 $check --blender $exe --output $prior --group isolation
python -I -B -X utf8 $check --blender $exe --output $full --all
```

按发布需求在分组和全量之间选择，避免对同一二进制重复执行。纯测只判断构造回执、文件证据与执行计划，不证明宿主验收通过。

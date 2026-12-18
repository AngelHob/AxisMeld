# 发行包的生产工程增量验收

Selection 的验收表已覆盖工具切换、密集选择与插件窗口。8b299a 后增加面书签和分离，后续又改变合并及编辑态复制。旧包结果不能替代新包。先核对解包版 SHA、候选脚本版本和同一轮已通过记录，已覆盖的行直接引用。所有进程串行，任一失败停在该项并保留现场。显卡异常时中断图形队列，不主动复现。

## 新增判据

已有 axismeld_join_tide 检查用户层、面环、权重、成员和重开，Tide07 生成器仅检查原软管末端运动。复用本轮 hose 通过目录，核对脚本、程序、工程清单与模块摘要，另复制两份资产文件和贴图到新目录。只在私有桌面离线后台打开副本。先取原资产 1 至 144 帧每个顶点的求值世界坐标，再打开回并文件，在回并件编辑态添加活动面层，用真实整物体复制操作生成独立网格，不保存。

按 ReviewIdPOINT 对齐原点，分离切边保留的一对多点全部比较。验证父级与 Armature、混合权重点、原件、回并件和编辑复制件每帧偏差不超过 1e-5，另报接缝点和混合区峰值。原软管末端局部位移第 96 帧超过 0.5，第 144 帧回位误差小于 1e-4，防止静止假通过。仅针对 Tide07 原资产单一骨架修改器，不覆盖重拓扑修改器、运动模糊或像素一致性。

## PowerShell 运行顺序

在仓库根执行。预设 $exe 为候选解包目录中 AxisMeld.exe 的绝对路径，$out 为本轮新目录，$project 为 Tide07 根目录，$mayapy 指向 Maya 2026 的 mayapy.exe，$bundle 指向本地 LoopTools 4.7.7 包。发行清单与摘要核对由打包流程负责。已通过相同二进制和测试脚本的项目可跳过。

```powershell
$t = (Resolve-Path -LiteralPath 'tests/python').Path
function Invoke-ReleaseCase([string]$file, [string]$folder, [string[]]$extra) {
    python -B -X utf8 $file --blender $exe --output "$out/$folder" @extra
    if ($LASTEXITCODE -ne 0) { throw "Failed $folder" }
}
Invoke-ReleaseCase "$t/axismeld_copy_active.py" copy @('--fixtures',$t)
Invoke-ReleaseCase "$t/axismeld_join_tide.py" tide @('--fixtures',$t,'--project',$project)
Invoke-ReleaseCase "$t/axismeld_tide_join_deform.py" deform @('--fixtures',$t,'--seed',"$out/tide")
Invoke-ReleaseCase "$t/axismeld_join_history.py" history @('--fixtures',$t)
Invoke-ReleaseCase "$t/axismeld_face_bookmark_mixed.py" maya @('--fixtures',$t,'--mayapy',$mayapy)
Invoke-ReleaseCase "$t/axismeld_max_named_roundtrip.py" max @('--fixtures',$t)
Invoke-ReleaseCase "$t/axismeld_plugin_menu.py" plugin @('--fixtures',$t,'--looptools',$bundle,'--only','history-zh')
```

- copy 补齐编辑态临时活动层、无活动层等直接数据 API。history 真实合并、撤销、重做、换活动件分支。插件窗口以 Flatten 叠加组件复制并逐步撤销和重做。
- maya 默认两种格式，核对原生 .ma 和 .mb 的对象、面、快速集和混合组保留。失败时只补跑缺少的一种，追加 --extension ma 或 mb，改用新目录。max 需要本机原生 3ds Max，检查新建和副本回写的命名集及句柄。两项均不说明角色动画可以跨格式无损往返。
- windows_delivery 的 extracted-check/tool-switch 已有同二进制成功记录时不再发起同套工具热键。若缺失，补齐发行流程对应 suite，单项通过不能替代整包判定。
- 如需验收渲染入口，单独串行运行 `Invoke-ReleaseCase "$t/axismeld_render_output_events.py" render @('--tide',$project)`。这项检查原镜头及输出，不代替逐点变形验证。

## 开发版实际对照

Tide07 软管共 138 个原始点，含 36 个混合权重点、6 个分离接缝点。原件、分离后合并及编辑态整物体复制分别核对 144 帧，所有对应点的世界坐标最大偏差均为 0。末端位移 0.890603，第 144 帧回位误差为 0，混合区最大运动量 0.603304。首次试验因测试脚本没有创建存放副本的目录而中止，补齐目录后完整通过。这里只对该资产和骨骼修改器作结论。

验收记录复用须同时满足[运行时与驱动校验](2026-12-18-reuse-checks.md)。跨路径核对发行包时再检查打包回执的程序、ZIP 与全量文件清单摘要。不得仅凭 EXE 相同跳过更换过脚本的验收。

## 多切割内复制与换页

发行包解压到独立目录，令 $exe 指向解压目录内的 AxisMeld.exe，$out 为项目以外的本次临时目录。下列两批按顺序运行，不能并发启动图形窗口。详见[刀具脚本](2026-12-18-knife-batch.md)和[独显脚本](2026-12-18-reuse-checks.md)。需要恢复时用新的输出目录，将前一次目录交给 --reuse。不要把跨版本的原始截图或手工复核当成本次通过。

```powershell
python -I -B -X utf8 tools/axismeld/check_knife.py --blender "$exe" --output "$out/knife" --all
if ($LASTEXITCODE) { throw 'Knife batch' }
python -I -B -X utf8 tools/axismeld/check_isolation.py --blender "$exe" --output "$out/isolation" --all
if ($LASTEXITCODE) { throw 'Isolation batch' }
```

以选中四边面、旁有一个独立三角面的测试物体为例。原始 7 点、7 边、2 面，多切割落三点按 Ctrl+D 时两物体都未切，刀具保持。Q 后原件 10 点、11 边、3 面，副本保持原始形状。一次撤销应回到已选四边面的单件，重做恢复两件。仅在未按 Q 之前复制时合并历史。手工更改刀线落点后，不应继续套用此处的固定数量。无副本的对照有独立规则，离开视区和子窗口关闭也分开验收。

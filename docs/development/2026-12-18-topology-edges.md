# 拓扑边界串行验收

在 Windows 私有桌面通过 check_isolation 的独占锁、顺序驱动、独立目录、输入摘要及复用流程验收。默认顺序为 path、linked、poly、safety、asymmetric、xray-key、xray-setting、poly-xray。--group depth 包括 depth 与 depth-xray，--all 纳入这两项共十项。每项使用同一 --blender，夹具与测试统一放在 --fixtures 下。输出新建，原始文件不改写。

每次按实际参数验证宿主和脚本哈希、依赖、日志终点、进程、样本、阶段完整顺序和操作后状态。最短路径与连选核对左右对照及遮挡结果，建面核对实际拓扑、属性、状态和作用域，透显核对模式来源、穿透前后选择、双区范围与像素对照。截图逐张校验格式并纳入摘要。明确排除成功复现旧故障的 baseline 和只改通过位的失败结果。

audit --batch 仅离线复核完整默认组或全部组，重算现有工具、运行时、脚本、夹具和证据摘要。audit --case 名称 目录 只检查原始单项的可观测结果，缺少原批次来源链，不能用来构造复用回执。验收基于本地可信脚本和来自自身运行的文件，不能证明恶意重造的全套回执或替代人工图像检查。离线测试使用既有回执做结构与变异检查，不将不同日期构建合并成通过结论。

## 调用

与 check_isolation.py 并列安装。PowerShell 中以仓库为工作目录，$exe 指向待测程序，$out、$next 为程序目录以外的两个全新目录。

```powershell
$tool = 'tools/axismeld/check_topology_edges.py'
python -I -B -X utf8 $tool --list
python -I -B -X utf8 $tool --blender $exe --output $out --all
python -I -B -X utf8 $tool audit --blender $exe --batch $out
python -I -B -X utf8 $tool --blender $exe --output $next --all --reuse $out
python -I -B -X utf8 $tool audit --blender $exe --case path "$out/path"
```

当某项首次失败时，串行驱动停下并保留此前各项回执。--reuse 可读取中断批次中完整的各项，未通过复核的项目重新执行。若来源路径指向旧批次，须连同原始证据一起保留。外层驱动的标准输出副本不参与摘要，子进程退出结果和实际宿主 events.log 参与校验。

# Max 隐藏面命名集样本的独立重开验收

只用于下述原生探针生成的同批合成文件，不用用户工程。两个同名 Twin 的句柄以原始顺序确定，不能依赖一次运行分配的固定数字。ProbeSet 物体组只含第二个；两者各有同名点、边、面集。第一物体隐藏面 1 和点 1、4，保留边 3 的选择，第二物体不隐藏。保存主工程后仅在第一个物体的世界 Y 上加 0.5 米。

1. 显式提供本批源文件与回写文件的 SHA-256，检查两者不同且与原生记录、隐藏样本、导入副本及更新回执一致。显式提供受信的 axismeld_max_subobject_probe.py；它的脚本版本由规范化 LF 摘要固定，隐藏样本回执可来自同一脚本的 LF 或 CRLF 检出。脚本副本实际执行前仍逐字节校验。工程、回执和所有原件的摘要始终按原始字节计算。不得从传入样本目录导入代码。
2. 在独立桌面、独立 INI、安全场景选项下只启动一个全新 Max 2026。依次打开基线和回写件的临时副本，中间重置为空场景。先记每次载入后的物体选择、三域位图、隐藏位图、物体组、拓扑和两种矩阵。物体选择直接比较两次打开的值，隐藏验收中的面板选择是在主动聚焦后记录，不能当作启动时选择。两次核对原始组件选择和隐藏位图。
3. 之后只在内存中取消副本隐藏，用独立探针 measure(create=False) 给每组设置无关选择，再按物体与域实际激活，校验名称、编号、端点、点坐标和面环。验收不调用产品的子对象集读取器。核对系统单位、绝对位置及物体和节点矩阵的差值，平移容差 1 微米。禁止保存。回执异常、物体或组件选择改变、隐藏改变、名称或成员不同、单位或矩阵改变、超时以及文件变动均不能通过。

## 生成与复跑

在 Windows 仓库根运行。将 AXISMELD_TEST_EXE 指向本次可信构建，AXISMELD_AUDIT_ROOT 指向全新输出目录。各命令必须正常退出才能继续。

```powershell
$w = $env:AXISMELD_AUDIT_ROOT
$t = 'tests/python'
$e = 'scripts/modules/axismeld/exchange'
$h = "$t/axismeld_max_subobject_probe.py"
python -B $h --output "$w/raw" --exchange $e
python -B "$t/axismeld_max_hidden_accept.py" --seed "$w/raw" --helper $h --exchange $e --output "$w/hidden"
$src = (Get-FileHash "$w/hidden/face1/seed/probe.max" -Algorithm SHA256).Hash
```

以下独立 Python 片段用私有桌面串行启动两次后台进程，先导入保存，再重开回写。另可复用项目内同等隔离驱动。

```python
import os, sys
from pathlib import Path
tests = Path("tests/python").resolve()
sys.path.insert(0, str(tests))
from axismeld_monitor_runner import run_private
from axismeld_test_environment import isolated_environment
w = Path(os.environ["AXISMELD_AUDIT_ROOT"]).resolve(strict=True)
exe = Path(os.environ["AXISMELD_TEST_EXE"]).resolve(strict=True)
for name in ("bridge", "patch"):
    out = w / name
    out.mkdir()
    cmd = [str(exe), "--background", "--factory-startup", "--offline-mode", "--disable-autoexec",
           "--python-exit-code", "1", "--python", str(tests / "axismeld_max_component_bridge.py"),
           "--", "--seed", str(w / "hidden/face1")]
    if name == "patch":
        cmd.extend(["--reopen", str(w / "bridge")])
    status = run_private(cmd, isolated_environment(out), out / "events.log", timeout=300)
    if status["returncode"] or status["foreground"] or not status["samples"]:
        raise RuntimeError(status)
```

继续在同一 PowerShell 中运行。可先追加 --check-only 只核对材料，该模式不产生验收结果。跨机器使用时应把首次生成时记录的两个摘要一并带过去。

```powershell
$dst = (Get-FileHash "$w/patch/changed.max" -Algorithm SHA256).Hash
python -B "$t/axismeld_max_hidden_reopen.py" --seed "$w/hidden/face1" --bridge "$w/bridge" --patch "$w/patch" --source-sha256 $src --changed-sha256 $dst --helper $h --output "$w/audit"
```

--fixtures 默认取脚本所在 tests/python，--exchange 默认取同一仓库的交换模块。仅在可信检出之间切换。诊断见 audit/events.jsonl、audit/observed.json 与 hashes.json。仅成功时生成 result.json。

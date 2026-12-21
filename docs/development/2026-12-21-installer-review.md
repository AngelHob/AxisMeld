# Windows 安装器回退审查 · 2026-12-21

沿用[固定目录升级与卸载](2026-12-17-windows-upgrade.md)的清单、登记和个人文件保留规则。只调整文件切换抛出异常后的恢复步骤。

用两个临时文本文件执行原回退循环。最后写入的文件被占用时，首个逆向移动抛错，另一个文件仍为新版，旧版都留在备份目录。若最后写入的文件已被编辑，原逻辑把编辑内容移回暂存区，随后 Setup 会递归清理该目录。

- 将新版文件移回暂存区之前，保持禁止写入、允许重命名的只读句柄，核对内嵌清单摘要。内容变化、文件占用或不可读时保留现场。
- 逐件反向恢复，保留冲突路径，不覆盖已有文件。若仍有冲突，旧启动程序留在备份目录，避免启动混合版本。提示首个失败文件、原因及备份路径。完整回退仍报告最初的安装错误。
- 用独立 .NET 临时文件覆盖正常回退、锁定、编辑和旧文件恢复冲突。测试不调用登记、安装或卸载入口。不处理断电、强制终止或重启后的恢复。

## 验证

在仓库根目录运行以下命令。使用单独的 PowerShell 进程，将 TMP 和 TEMP 指向已创建的空白测试目录。测试只在该目录内生成临时文件。

```powershell
$csc = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -products * -latest -find MSBuild\Current\Bin\Roslyn\csc.exe
$refs = 'mscorlib','System','System.Core','System.Web','System.Web.Extensions' | ForEach-Object {"/reference:${env:ProgramFiles(x86)}\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8\$_.dll"}
& $csc /noconfig /nostdlib+ /nologo /platform:x64 /codepage:65001 /deterministic+ /optimize+ /debug- /highentropyva+ @refs "/out:$env:TEMP/test48.exe" tools/axismeld/installer/Maintenance.cs tools/axismeld/installer/TestRollback.cs
if ($LASTEXITCODE -eq 0) { & "$env:TEMP/test48.exe" }
python -B -X utf8 -m unittest discover -s tools/axismeld/installer -p 'test_*.py'
```

.NET Framework 4.8 x64 四项通过。另有 Python 离线回归 21 项通过，升级测试模拟登记和进程调用。本次没有安装成品或操作注册表。

## 并发保存与启动器占用复查

在独立目录用真实 Rollback 复现两种冲突。散列 32 MiB 文件期间，编辑器可用原子替换完成保存。允许删除共享的打开句柄仍指向原文件，按名称移动的却是新内容，随后 Setup 清理暂存区会丢失该次编辑。另一次只对新版启动器持有只读句柄，回退后安装目录留下新版启动器和旧版库。

此次替代前述“先散列再移回暂存区”的步骤。先将新增文件移到同盘备份目录中的唯一临时名，再对移走的文件核验，符合清单才删除。检测到编辑或读取失败时尝试无覆盖地移回原位，原位已被再次保存则保留两份并报告备份位置。原位置有新文件时报告冲突。回退不再借用 Setup 必定清理的暂存目录。

Apply 最后放置新版启动器。逆向处理它时若失败，立即停止换库，旧版仍整套留在备份里。其余文件的冲突继续逐件恢复，旧版启动器依旧最后恢复。独立调用同一回退函数，保留正常、普通文件占用、改写和卸载冲突，增加新版启动器占用、校验中再次保存和双份编辑的验证。

更新后 .NET Framework 4.8 x64 七项通过。另用独立保存线程复验 32 MiB 文件。回退期间原位再次保存触发冲突，编辑内容留在原位，暂存区无该文件。锁住新版启动器时安装目录保持新启动器与新库，备份保留旧启动器和旧库。未调用 Setup、注册表或真实安装目录。未模拟断电与进程强制终止。

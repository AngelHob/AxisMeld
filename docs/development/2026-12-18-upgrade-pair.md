# M130 本机双路径升级验收

本工具与 installer/verify.py 互补。后者验安装器异常路径和模拟旧清单。本项以两轮受信任的实包验证已登记升级及便携包接管。只支持具备 Maintenance.TestId、CheckTarget 与私有卸载登记的 AxisMeld Windows x64 安装器。散列只能确认与受信任样本一致，无法证明任意外部程序遵循隔离协议。

## 输入与核验

从已签收的交付记录取得新旧 Setup 和 ZIP 四个 SHA-256，均为必填，不能运行输入程序来查询。两轮均需 installer/build.py 产出的 receipt.json，默认位于各 Setup 旁，也可用 --old-receipt 和 --new-receipt 指定。比对安装器名称、长度、摘要、来源、程序摘要、文件数和 ZIP 摘要，读取各自的 uninstallerSha256。核对两份 ZIP 的全量清单和文件字节，拒绝重名、重定向、越界、保留设备名或卸载器占位。预检完成后才允许启动安装器。使用独立的新输出目录和较短的本机路径，父目录需存在。

```powershell
python -I -B -X utf8 tools/axismeld/installer/verify_upgrade.py --output $newRoot --old-setup $oldSetup --old-setup-sha256 $oldSetupHash --old-zip $oldZip --old-zip-sha256 $oldZipHash --new-setup $newSetup --new-setup-sha256 $newSetupHash --new-zip $newZip --new-zip-sha256 $newZipHash
```

## 验收顺序

1. 串行建立 registered 和 portable 两个测试根。各用独立随机 UUID、TEMP/TMP/TMPDIR、固定子目录和私有测试登记。测试键必须原先不存在。没有生产安装路径或注册键参数，不创建快捷方式，不执行登记内容。每次调用前再次校验本机真实路径、测试环境和二进制摘要。
2. registered 先安装旧版，核对原文件、卸载器及位置登记。portable 将旧 ZIP 校验解包到目标，确认没有登记。两例均加入工具架、工作区、插件和中文路径工程的模拟用户文件。使用同一例的 UUID 和目标原位安装新版。核对版本、程序、清单、卸载器、登记命令、全部用户文件和完整目录清单。用户文件只做字节保留测试。
3. 原生 Maintenance.Apply 对未登记 ZIP 只接管新旧交集。旧版独有文件未移除也算失败，列入 unexpected，不豁免、不手动删除。登记路径验收同样严格。发现不一致时，仅在能证实当前版本、私有登记、目标、清单与卸载器身份时尝试清理。
4. 仅从受约束目标运行经核对的 Uninstall.exe --quiet。等待异步工作进程删除测试登记、程序、卸载器和暂存目录。核对只剩用户哨兵。临时自复制的卸载工作程序仅在名称、位置、摘要一致并已结束后清理。卸载器未清掉测试登记则报失败，不直接删除注册键掩盖问题。失败目录留作诊断。

根目录 result.json 包含两轮来源与摘要、清单增减、分路径阶段、程序返回码、私有键移除和卸载后清单。中断、任一路缺测或未能证明清理完成均不通过。纯测只覆盖构造归档、输入和路径约束、清单差异与模拟生命周期，不调用 Windows 安装器或读写注册表。本工具不验证日常用户配置、宿主启动或第三方扩展功能。

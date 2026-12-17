# Windows 单文件安装包

这份说明仅记录旧版。Studio 起使用[固定目录、升级与卸载](2026-12-17-windows-upgrade.md)。

## 安装行为

安装包使用中文版 Windows 窗口。默认装到当前账号的 LOCALAPPDATA 下，目录名包含版本与批次。浏览按钮选择父目录，自动附加版本目录名。用户可以改成另一个尚不存在的本机绝对路径。安装不需要管理员权限，不登记文件关联、不写注册表、不迁移个人设置，也不自动运行程序。安装完成后可直接启动 AxisMeld.exe。创建桌面快捷方式需要用户勾选，已有同名快捷方式保留。

每版独立安装。原版 Blender 的兼容入口仍在偏好设置中。卸载前先备份安装目录中的 portable 和自行放入的文件，再移除该版本目录与其快捷方式。保留其他版本和用户工程。

## 构建与完整性

在[现有 Windows ZIP 交付](2026-12-15-reproducible-windows.md)之后运行。使用 Windows x64、Python 3.11+、Visual Studio Build Tools 的 Roslyn C# 编译器和 .NET Framework 4.8 引用程序集。运行端使用 Windows 自带的 .NET Framework 4.8，无需 Python、解压工具和网络。

1. 从本次构建凭证传入已核对的 ZIP SHA-256 和完整功能提交。构建脚本验证原 ZIP、源版本、公开入口与清单，拒绝越界、重名、符号链接、设备名和大小不一致的条目。
2. 使用确定性编译，把原 ZIP 字节和逐文件校验清单作为资源直接嵌入 EXE。原 ZIP 保持不变。比较复建结果时使用同一 ZIP、批次名、源文件和编译器。此流程不含数字签名，向外发布时同时提供独立 SHA-256。未签名文件可能出现 Windows 信誉提示。
3. 安装前核对内嵌 ZIP 散列，写入新建的同级临时目录并逐文件验证。完整通过后一次重命名到新路径。拒绝覆盖、路径重定向和非本地路径。失败或取消只清理本次未完成的暂存内容。快捷方式失败时保留已完成安装。

## 复验

在开发分支根目录运行。示例假定 `$zip`、`$zipSha256`、`$sourceCommit` 已取自可信的本次交付凭证，`$out` 位于源码外。构建和验证目录均应为新路径。

```powershell
$name = 'AxisMeld-2026.12.16-Redock-Setup'
python -I -B -X utf8 tools/axismeld/installer/build.py --archive $zip --source-commit $sourceCommit --sha256 $zipSha256 --output "$out/installer" --name $name
python -I -B -X utf8 tools/axismeld/installer/verify.py --archive $zip --installer "$out/installer/$name.exe" --output "$out/installer-check"
```

可用 `--csc` 指定 Roslyn 的 csc.exe。构建目录含安装程序、同名 `.exe.sha256` 和 `receipt.json`。对外提供前两项，凭证留作发布审核。安装程序 `--verify` 仅校验嵌入内容。`--install <新目录>` 进行无界面安装，可用 `--shortcut-in <已有目录>` 指定快捷方式位置。无界面命令成功退出码为 0，失败为 1，参数不合法为 2。快捷方式建立失败不回退已完成的安装。自动测试只使用指定输出目录。

先用上一版 ZIP 在隔离目录检查编译、完整性、中文空格路径、重复安装、已有空目录、同名快捷方式、损坏包和校验失败。正式版重复安装校验，核对程序与原 ZIP 一致。公开回读的文件再次比对体积、散列和内嵌校验。清单校验不能代替正式版界面与渲染回归。

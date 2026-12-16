# AxisMeld Windows 默认 Maya 界面验收 · 2026-12-16

[Windows x64 发布页](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-retention-preview) · [功能源码](https://github.com/AngelHob/AxisMeld/commit/2430a17d12599df4c3e929d44cb22a6e9e160c0a) · [试用与键位](../development/2026-12-15-windows-pilot.md) · [接手指南](../../CONTRIBUTING.md)

## 从解压到第一次编辑

1. 将整个 ZIP 解压到新的可写目录，双击根目录唯一的启动程序 `AxisMeld.exe`。无需导入任何人的偏好或启动文件。默认进入 Maya 布局，使用 AxisMeld Maya 2026 键位。
2. 需要原生工作区时，点左上角菜单的第一项“偏好设置”，在“界面 → 显示”选择 **Blender 兼容界面**。切回时走 Blender 的编辑 → 偏好设置 → 界面 → 显示 → AxisMeld (Maya)。保存偏好后重启仍保持选择。场景内容不因界面切换而删除。
3. 运行时偏好通常在 `portable/config`。保留旧目录和工程副本。只想更换语言时，在 Preferences → Interface → Language 设置即可。

## 交付物校验

| 项目 | 值 |
| --- | --- |
| 功能提交 | `2430a17d12599df4c3e929d44cb22a6e9e160c0a` |
| 上游基线 | Blender 5.4 Alpha，`754ebe3c4b4e1402a159df6e1e58823cc93ef887` |
| ZIP | `AxisMeld-2026.12.16-retention-preview-windows-x64.zip`，280,216,374 字节 |
| ZIP SHA-256 | `f3b0e364eb056995f37def129ea50b35c86c0199b38600a2b69d60ed331952d1` |
| AxisMeld.exe SHA-256 | `ab1f1f759ad6d2d562c1457bc07653d441e27093dfbf9e36fa57958652fc207c` |
| 构建清单 SHA-256 | `2757eb067bafa1438b596b9e62d10e8cfb350be4c79fc93dfe58e42d5b88af78` |
| 包内核对 | 6538 个文件、176 份选定资源、29 份许可文件，896 个 Python 脚本 |

Windows x64 增量 Release 构建，重新编译了本次修改的九个 C++ 单元，核对两份独立安装和运行脚本。开发安装的 blender.exe 与公开包的 AxisMeld.exe 字节一致。公开包根目录不再附带其他启动器和诊断脚本。候选、暂存、解压和 GitHub 匿名回读均已校验。公开包和下载副本分别执行工厂后台启动及九组窗口回放。

## 复现与结果

| 检查 | 结果 |
| --- | --- |
| [启动和偏好](../../tests/python/axismeld_interface_startup.py) | 六个独立进程，覆盖空配置首帧、实际点击两个偏好按钮、两次重启、连续两次新建、旧启动文件和直接打开旧工程。原始旧文件与配置 SHA-256 不变 |
| [窗口和页签](../../tests/python/axismeld_dock_history_events.py) | 旧版八组失败，新版八组通过。35 和 77 mm 分开保存，UV 与图像子类型独立，浮起、复制、整组移动和临时全屏返回通过 |
| [视图栏](../../tests/python/axismeld_viewport_strip_events.py) | 浮窗 UV 按钮实际返回，标题栏及工具设置行扩展回调、局部恢复、Ctrl 与 Shift 选择操作通过。另在开发构建逐个往返 23 种非 3D 编辑器 |
| [工具架](../../tests/python/axismeld_shelf_events.py) | 常规与窄窗回放通过。每页独立恢复、重复工具、改名与重建、外部重排、损坏后的有效布局及文件保护 |
| [跨版本工程](../../tests/python/axismeld_production_workflow.py) | 从 Controls 建立样例，核对编辑、撤销与重做、保存、重开、历史版本、定时自动保存恢复、第二份空配置。解压程序实测 60.22 秒触发 |
| 其他 | 45 组独立 Python 共 486 项、4 组原生 CTest、28 组窗口回放、31 项运行时输入和键位测试、本机 Maya 交换样例、14 项测试页浏览器检查通过 |

在源码根目录使用 PowerShell。目录参数必须指向实际解压位置，点击回放使用 100% 界面缩放。

```powershell
$exe = (Resolve-Path '.\AxisMeld-Preview\AxisMeld.exe').Path
$testRoot = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid())
python -B tests/python/axismeld_interface_startup.py --blender $exe --output "$testRoot/startup" --click
python -B tests/python/axismeld_dock_history_events.py --blender $exe --output "$testRoot/history"
python -B tests/python/axismeld_viewport_strip_events.py --blender $exe --output "$testRoot/viewport"
python -B tests/python/axismeld_shelf_events.py --blender $exe --output "$testRoot/shelf"
```

## 尚待人工验证

[测试页](https://angelhob.github.io/AxisMeld/)保留原有 547 项，新增 RET-01～04。当前共 551 项，有效 534 项，其中 489 项待人工确认。历史已测标记 47 条，未将自动测试记为人工通过。

旧文件已混在一起的编辑器历史只能按保存顺序归属。实体跨屏、热插拔、第三方插件和实际生产工程仍需验证。显式命令行 `--factory-startup` 保留上游诊断基线，日常双击使用默认 Maya 界面。此包为生产试用预览，保留旧版和工程副本。

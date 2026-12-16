# Windows 预览验收 · 崩溃报告、工具拖选与侧栏回收

本轮对照同日的 [Render 预览](2026-12-16-render-acceptance.md)，验证 Windows x64 上的交互、保存恢复和分发。仍属生产试用阶段。自动回放和受控故障测试不能代替实际工程、设备与人工验收。

## 交付身份

[下载和校验文件](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-crash-preview) · [功能源码](https://github.com/AngelHob/AxisMeld/commit/0f6f3daeeaa97ae9e1a2f46a954d9d8508239a70) · [验证摘要](2026-12-16-crash-preview-snapshot.json) · [安装操作](../development/2026-12-16-installer.md)

- 当前标签 `axismeld-2026.12.16-crash-preview`，源码 `0f6f3daeeaa97ae9e1a2f46a954d9d8508239a70`，上一版源码 `75eb178131d6c040aa048f6e5a7a12ec629700d1`。
- 两种下载都来自这次完整构建，包含 6544 个文件、902 个 Python 脚本。核对 183 项资源和 29 份许可文件。
- 从同一 ZIP 独立复建的安装器、校验文件和本地构建回执逐字节一致。安装器未签名。请先核对同名 `.sha256`。安装器和 ZIP 分别下载并完成匿名回读校验。安装器 `--verify` 校验内嵌 ZIP。分别用发布前和匿名下载的安装器独立安装，逐一核对文件和测试目录内的快捷方式，确认两者都会阻止覆盖已有目录并拒绝损坏包。

| 下载或程序 | SHA-256 |
| --- | --- |
| [AxisMeld-2026.12.16-Crash-Setup.exe](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-crash-preview/AxisMeld-2026.12.16-Crash-Setup.exe) | `d891640dcd0b2049c1483186780e1d66cdace67af7792398682d213ab44ebc4f` |
| [AxisMeld-2026.12.16-crash-preview-windows-x64.zip](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-crash-preview/AxisMeld-2026.12.16-crash-preview-windows-x64.zip) | `f65aeab1fb8fbf8dfef0c70e618f7d0e922339efb9bcf7130d5002ed7b033ce6` |
| 安装或完整解压后的 `AxisMeld.exe` | `c5bb28676601e91c306c8305266a20bcc33ad56d016724d8cc2c3380dd218c6e` |

## 本轮交互

在本次构建、压缩包解压副本及匿名回读副本中分别检查程序身份、退出码和窗口前台记录。以下脚本位于 `tests/python/`，运行方法见[交付与构建](../BUILD_AND_DELIVERY.md)。

| 测试入口 | 本次证据 |
| --- | --- |
| RET-22 [崩溃报告](../development/2026-12-16-crash.md) | `axismeld_crash_report.py` 每轮记录 15 项。使用隔离数据、受控退出与模拟网络。默认只在本地生成脱敏报告。主动开通并允许联网后，程序才可向公开 GitHub Issues 提交。测试未用真实凭据提交 Issue。 |
| RET-23 [工具拖选](../development/2026-12-16-tool-select.md) | `axismeld_tool_select.py` 每轮记录 35 项。普通启动后从空白处左拖框选并保留变换工具。Shift 切换、Ctrl 减选、Ctrl＋Shift 添加。保留工具手柄和专用拖动。补充 19 项显示回放与 4 项主动工具回放，核对“拖动”标签、备用工具菜单和饼菜单、手动选择、主动工具直拖和中文显示。 |
| RET-24 [浮窗回收](../development/2026-12-16-redock.md) | `axismeld_sidebar_return.py` 每轮记录 4 项。测试拖手、页签、侧栏可见与隐藏、取消和原有视图状态。另有 4 项中英文窗口重叠回放。 |
| RET-25 [工作区与菜单集](../development/2026-12-16-workspace-popup.md) | `axismeld_workspace_popup.py` 检查工作区菜单、单独的工程工作区改名对话框及菜单集。只列建模、绑定、动画、特效、渲染。自动配置保留，并显示当前实际生效的菜单。 |

带个人工作区的启动复测按实际保存的页签检查。初次检查错误地固定要求通道盒。相同配置在前后两版都还原为建模工具包和 3D 视图两页，切回视图后可打开属性编辑器和通道盒。用配置副本确认分离为浮窗后可拖回侧栏。此标签版本仍有一处限制，已经与目标视图合成同一组的分类页不能一步拖入该视图的侧栏，需先拖成浮窗。

崩溃报告只覆盖观察器已启动且能识别的 Windows 交互进程故障。复现步骤用于提示操作顺序，不能保证重现。自动提交会使用用户授权账号公开创建 Issue。撤销本机授权不会删除已公开的内容。

## 回归与范围

- 通过 47 套独立 Python 测试、508 个用例及 8 步快速检查。CTest 的 4 组原生测试和 6 组运行时测试通过。首次输入审计发现旧快照未更新，已刷新。安装测试中 Shift 框选的旧断言已按 Maya 切换规则更新并独立复验。侧栏模式回放还发现 Q 键循环回归。修复后重新构建，正式提交复验通过。 在上次候选的并行窗口回放中，工具箱双击有一次未切到工具页。同一程序独立重试两次通过，原因仍未确定。请用实体鼠标和实际设备另行复核。
- 原生安装 28 组窗口回放、打包和公开回读各 9 组窗口回放通过。首轮跨窗口测试中，系统未激活临时桌面的外部焦点窗口。保留首次记录，同一程序单独复测两次通过。 对照 9 类既有功能入口，未发现缺失。
- 复测个人工作区、启动、属性页签、通道盒、工具箱、时间轴、侧栏焦点、底部搜索与层编辑器。保留有界面时同步执行 Cycles 渲染的既有调用。Vulkan 和 OpenGL 指窗口绘图后端，不能代表所有渲染设备和驱动。
- M5 使用 15 份样件副本，比较场景结构、链接、扩展和 Maya 往返。定时自动保存耗时 60.13 秒。验证保存、旧版本和自动保存恢复。受控退出发生在写入完成后，未模拟写入中断或断电。全套迁移未发现丢失，仅更新主文件或依赖仍可能缺失库链接。
- [测试站点](https://angelhob.github.io/AxisMeld/) 对应 Pages 提交 `c696caca6c648abb3c2427e9326b99d5a65e13c8`。共 572 项，当前 555 项，当前待测 510 项。RET-22 至 RET-25 保持待人工验收。

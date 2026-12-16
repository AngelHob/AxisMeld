# Windows 预览验收 · 同组页签拖回侧栏

[发布页和校验文件](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-redock-preview) · [功能源码](https://github.com/AngelHob/AxisMeld/commit/2fbf6ec9b1e864d97ce8e19d8532704833a8891f) · [测试与文件摘要](2026-12-16-redock-preview-snapshot.json) · [安装说明](../development/2026-12-16-installer.md)

## 复现与改动

将右侧的通道盒或属性编辑器拖到 3D 视图中央，使两页合成一组。点回 **3D 视图**，将旁边的分类页签拖到视图右侧栏或其收起前所在的边缘。Esc 应取消拖动。再次拖动并松开后，原视图应保持不变，右侧出现对应分类，刚才的独立分类页消失。

[上一版](2026-12-16-crash-acceptance.md)能画出目标预览，释放时因来源和目标为同一区域而拒绝。用上一版的公开下载文件运行新增测试，看到两个页签仍然存在。在同一组内，新版本只允许收回非活动的独立分类页，保留整组拖动、正常视图、插件、历史和最后一页的已有规则。详见[侧栏设计](../development/2026-12-16-redock.md)。

## 下载身份

Windows x64，基于 Blender 5.4 Alpha。标签 `axismeld-2026.12.16-redock-preview` 对应 `2fbf6ec9b1e864d97ce8e19d8532704833a8891f`，上一版功能提交为 `0f6f3daeeaa97ae9e1a2f46a954d9d8508239a70`。安装器未签名，下载后请核对同名校验文件。新建目录独立安装，保留原版及原用户配置。

| 下载或程序 | SHA-256 |
| --- | --- |
| [AxisMeld-2026.12.16-Redock-Setup.exe](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-redock-preview/AxisMeld-2026.12.16-Redock-Setup.exe) | `20fcef826b1fb5ca610f33f770249ac80abffa6cce0f10e244b5fcf9fbc0d431` |
| [AxisMeld-2026.12.16-redock-preview-windows-x64.zip](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-redock-preview/AxisMeld-2026.12.16-redock-preview-windows-x64.zip) | `b4d4ca999bcedbc7b31f5ae2550e546b63d70271e5b43eb4154d86494907d43e` |
| 安装或解压后的 AxisMeld.exe | `f99ad09ebb9b1c8035d84c17a6d556bcd9fb46a2f17036f944091c9d87a9d20f` |

从同一 ZIP 复建的安装器逐字节一致。匿名回读四项公开附件，核对文件长度、哈希和程序身份。发布前与下载后的安装器分别在隔离目录安装并校验 6544 个文件、快捷方式、禁止覆盖和损坏包拒绝。183 项选定资源与上一版一致。

## 验证范围

- 在原生安装、打包解压和匿名下载解压副本分别运行 [Windows 回归入口](../BUILD_AND_DELIVERY.md)。每轮 `axismeld_sidebar_return.py` 完成 8 项，中文和英文各验证通道盒、属性编辑器的浮窗或跨区拖回及同组拖回，核对取消、原视图和窗口、实际绘制、281 与 481 像素的测试宽度。使用已保存的两页布局副本，确认建模工具包也可直接拖回。个人配置和截图只保存在本地。
- 在便携包副本中，将 3D 视图、建模工具包、通道盒合成三页。锁定布局或按 Esc 取消时保留三页。解锁后拖回中间的建模工具包，原视图和通道盒都保留。切换到通道盒确认实际绘制后再拖回，原视图仍在。
- 每轮另有工具选择 35 项、崩溃报告 15 项、工作区和菜单集窗口检查。W、E、R 从空白左拖默认框选，原有拖动偏好保留。菜单集只列五个专业，工作区改名单独弹窗，保留已有工程副本。
- 每轮执行 6 个窗口渲染场景，覆盖 Vulkan 和 OpenGL 界面下直接调用、同步调用和原生界面入口。自动提交使用模拟端，无真实公开 Issue。仅在用户主动授权并允许联网后发送可识别的故障类别、版本和命令顺序。详见[崩溃报告范围](../development/2026-12-16-crash.md)。
- 原生安装通过 28 组窗口回放、5 组工作区与启动检查、4 项原生和 6 项运行时 CTest。快速检查 8 步通过。打包副本和公开下载副本各通过 9 组窗口回放。
- [测试站点](https://angelhob.github.io/AxisMeld/) 提交 `8cf5ac4f6159cb2d95141e57b899e70e6f5b2f73`。保留 572 条测试和原状态，扩充 RET-24 的同组步骤。以上为隔离窗口自动回放，实体手写笔、不同显示器和驱动、实际工程及第三方插件仍需人工验收。

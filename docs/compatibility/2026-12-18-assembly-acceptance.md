# Assembly · 实例、引用和复制后的选择集

[Windows x64 试用版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-assembly-preview)由[源码 264ed6813a1](https://github.com/AngelHob/AxisMeld/commit/264ed6813a12151fc3ff8fd1855118c77b3b1bae)构建。可从 [Workshop](2026-12-18-workshop-acceptance.md) 覆盖升级。当前版本更新了程序和脚本，不能只换其中一个。安装包、便携包不包含测试工程和本机用户配置。

## 文件核对

| Windows 文件 | SHA-256 |
| --- | --- |
| AxisMeld-2026.12.18-Assembly-Setup.exe | `3ae9d2b0f1a7f76ff7ee4db58684c0ae57c2b8eea52452695a8bbffd7d40a3ac` |
| AxisMeld-2026.12.18-assembly-preview-windows-x64.zip | `d1f4d0b7072755c3d73b40c1856c5c8dbde9378470b01fd48b1a9a3b7040e40e` |
| 包内 AxisMeld.exe | `bd8b8f37a3aab3ab9d7c6b9f6ef1cbee0579ec5fd074e0b281478c7d6f74e84e` |
| 包内 AxisMeld-build.json | `2b0ac96844cb74a3ddc9ec7250daa86ff1cc99132b55ec41f4594955e137de81` |

- 安装包与便携包对应相同的 6,589 个清单文件。解压后按路径、大小、散列逐项核对。9 项窗口验收、启动身份和工厂设置检查通过。在解压出的程序上增测 12 个对象复制按键状态和 14 个关联对象目录编辑状态，两次均正常退出，未占用前台。
- 安装器拒绝损坏包、受保护路径和文件被占用的安装。测试注册表项、快捷方式、连续覆盖、卸载和自定义快捷方式保留通过。
- 使用上一版清单的 6,585 个文件在独立位置升级。19 项新增或内容变化。工作区、工具架、插件和中文工程路径下的 4 个模拟用户文件在升级及卸载后均与初始散列一致。未修改实际用户安装。模拟文件用于核对保留行为，不验证具体插件功能。

## 工程与交互

| 测试项 | 结果与复核入口 |
| --- | --- |
| BAR-12、PR-09 | 验证 [Maya 和 Max 实例](../development/2026-12-18-mesh-instances.md) 的新建、回读和原件副本。[整组回写](../development/2026-12-18-instance-patch.md) 在 .ma、.mb、.max 各核对漏选拦截、共同顶点和 UV、单独改名及独立重开。 |
| PR-09 | 验证 [引用依赖](../development/2026-12-18-reference-protection.md) 和 [Max 外部场景预览](../development/2026-12-18-max-xref-view.md)。包括 Maya 已加载、延迟加载库内容变化与主工程未变时的保护，Max 同名、隐藏、只含外部场景时的 48 个面角和本地改名回读。 |
| MB-21 | [连续多切割](../development/2026-12-18-junctions.md) 从同一折点继续接线。Maya 2026.2 三步操作与两种格式重开，AxisMeld 12 个阶段、7 个点边面组，另有 8 个正例及 10 个应拒绝的样例。 |
| M3-07、MB-21、BAR-12 | [复制与来源身份](../development/2026-12-18-duplicate-identity.md) 核对 Ctrl+D、Ctrl+Shift+D、关联对象改名、成员增删、编辑模式撤销重做和三个格式的副本回写及新建导出。原件与副本身份分离。 |

工程测试使用独立样本和配置。宿主重开与打包验收分别记录。自动测试保留网页原有的人工结果。

## 使用限制

Blender 5.4 Alpha 基础上的未签名试用构建，未启用 OptiX。只打开可信工程。原生格式需另装对应软件，仍保留 FBX 备用。实例只有在共享关系、材质和数据均可验证时保留。Max 外部场景预览只覆盖可读取的可见部分和起始帧。插件节点、嵌套引用、跨目录贴图、复杂拓扑编辑和物理多屏、数位板仍需单独验证。此包的对象复制验证不覆盖网格编辑模式下复制点、边、面后的选择集恢复。图形测试串行执行，保留[历史中断记录](2026-12-16-endurance-risk.md)。

# Selection · 编辑网格、选择集与插件

[Windows x64 试用版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-selection-preview)对应[源码 1842dd792f3](https://github.com/AngelHob/AxisMeld/commit/1842dd792f393fab45f0528762fa4c67974da763)。可以从 [Assembly](2026-12-18-assembly-acceptance.md) 同目录升级。程序和脚本一起更新。面书签后续开发记录不属于此构建。

## 下载文件核对

| 文件 | SHA-256 |
| --- | --- |
| AxisMeld-2026.12.18-Selection-Setup.exe | `3fa1f5d1f80100cd4dee92b9cdfad5e47fd480df1a8b64621f1a1618477ed97b` |
| AxisMeld-2026.12.18-selection-preview-windows-x64.zip | `b86e2c617e7397c3b1b30b67baad5cb720d46c26f98fd40d6222d7e91cefadf6` |
| 包内 AxisMeld.exe | `13c1a4d63ee6f420a1d7ad7f0800cc4b4f3c4946e33cd44ac50a97b9a2962472` |
| 包内 AxisMeld-build.json | `f95dd686e00f6ab42ff0e2212499d4d511392c55a0a432c3ae81c59f40fe72b3` |

### 构建和安装

- 使用 [Windows 分发配置](../development/2026-12-18-delivery-targets.md)，保留 Python 安全检查，关闭开发断言及针对本机处理器的 Cycles 优化。首次构建遇到多个测试程序同时链接导致内存紧张，停止全量构建，保留记录。改为串行链接交付目标，重新核对 361 个源码资源和 1,260 个 Windows 依赖文件，复用同配置中间文件并重新安装。
- 首个包在工具交接后缺失正常退出日志，未发布。修复[最后一行输出](../development/2026-12-18-release-exit.md)后，以新提交重建。4 项原生测试和解包后 9 组窗口验收、Windows 程序身份及工厂设置启动均通过。9 组包括连续切换、手势、切割返回、工具入口、组合键、统一输入与界面。此结果不覆盖 Blender 的全部上游单元测试。
- 安装包和便携包按 6,592 个文件核对。安装器拒绝损坏包、文件占用和受保护目录。重复升级、旧版升级、快捷方式、自定义快捷方式保留、卸载与测试注册信息清理通过。在独立目录从实际 Assembly 便携包的 6,589 个文件升级，131 个文件新增或改变，工作区、工具架、插件及中文工程路径中的 4 份模拟用户内容在升级与卸载后保持原哈希。未改动日常用户安装。模拟内容只用于测试保留行为。

## 实际交互

| 入口 | 验收范围 |
| --- | --- |
| M3-07、MB-21 | [所选组件原位复制](../development/2026-12-18-edit-duplicate.md)保留同网格上已有的集合，核验重叠、另存、撤销与重做。编辑模式 Ctrl+D 仍复制所选组件。[编辑网格 → 复制整个物体](../development/2026-12-18-duplicate-command.md)保留原来的组件选择。 |
| RET-17 | [集合页撤销](../development/2026-12-18-set-focus.md)在解包版 10 万点工程追加 8 个阶段。筛选框有焦点时 Ctrl+Z、Ctrl+Y 操作文字，在空白位置操作网格，核对点、边、面和目录。 |
| PR-08 | 从“视图 → 网格上下文菜单”调用 LoopTools 4.7.7。在解包版简中界面复制顶面、对副本执行 Flatten，分别撤销两步并重做两步，6 次快照都核对坐标、选择与集合归属。安装和禁用仅影响临时配置。 |
| PR-04 | [选择状态检查](../development/2026-12-18-selection-cost.md)覆盖空选、多物体、隐藏和稀疏选择。菜单与热盒共用同一轮上下文检查。 |
| PR-05、PR-09 | 保留完整物体的隔离书签，处理[旧文件名称边缘的空白](../development/2026-12-18-legacy-bookmark.md)。[Max XRef 贴图路径](../development/2026-12-18-xref-texture.md)无法核实时跳过并提示。原生格式依赖另装并授权的 Maya 或 3ds Max。继续保留 FBX 备用通道。 |

Maya 面板上的 Ctrl+1 只切换独立显示。需要持久化时使用[“显示 → 隔离选择 → 书签 → 为当前对象建立书签”](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-C885C0EA-A412-4528-B387-11BF093A45CC.htm)。[Autodesk 的菜单说明](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36.htm)写明书签作为集随场景保存。可用“书签将与场景”定位。Selection 仅支持整物体书签，不能据此认定支持面书签。

## 大网格对照

同一台机器、相同夹具，比较开启开发断言的开发程序和最终解压程序。每行是单次测量。三种复制样本按组回读的成员摘要一致，包含共享数据和只复制非成员的样本。

| 原始点数和组数 | 开发程序复制耗时 | 分发程序复制耗时 | 临时快照字节数 |
| --- | ---: | ---: | ---: |
| 200,000，3 组 | 815 ms | 338 ms | 100,496 |
| 200,000，6 组，含共享网格 | 1,046 ms | 571 ms | 200,931 |
| 999,994，6 组 | 18,061 ms | 2,935 ms | 1,000,850 |

- [紧凑快照](../development/2026-12-18-compact-snapshot.md)和[写入后的成员复核](../development/2026-12-18-set-publication.md)已启用。最大样本的进程峰值提交内存分别为 415.73 和 632.97 MiB，观测到的增量分别为 30.36 和 116.86 MiB。分发程序耗时更短，进程峰值更高。临时快照、进程提交内存和显存是不同指标。两版编译开关不同，不能只凭本组数据归因。
- 40 万点工程连续建三组，分发版的建组用时为 231、144、230 ms。以上为合成样本，不代表所有工程的持续帧率。实际插件、复杂历史、拓扑变化与引用仍要用工程副本复核。

## 适用边界

本版源于 Blender 5.4 Alpha，未签名，未启用 OptiX。只处理可信文件。保留[系统图形故障记录](2026-12-16-endurance-risk.md)，本次图形验收串行进行。没有客户工程的完整生产验证，网页人工结果沿用原记录。

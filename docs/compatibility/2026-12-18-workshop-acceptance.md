# Workshop · 多切割和原生场景交换验收

[Windows x64 试用版](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-workshop-preview)由[源码 31f476543e5](https://github.com/AngelHob/AxisMeld/commit/31f476543e501b49ef2c63098944060abfad3596)构建。与[上一版 Isolation](2026-12-18-isolation-acceptance.md)对比，核心程序的校验值相同，更新内容为交互、交换脚本及发布文件。使用自建工程和独立设置，不包含工作素材、用户配置和原生场景样例。

## 文件核对

| Windows 文件 | SHA-256 |
| --- | --- |
| AxisMeld-2026.12.18-Workshop-Setup.exe | `0c146f44fab22e1bbcb2470d8068ec45d7372ef5bd61d4df98f088199b9d2b71` |
| AxisMeld-2026.12.18-workshop-preview-windows-x64.zip | `b3e55ec7e60b7e23c862510e2637fcc9c4a868ed687df074640a3cae50db611b` |
| 包内 AxisMeld.exe | `81946eb2a7b2a231724c9f7d759e196f138bc0d51fbae3324cedcb1b8607833b` |
| 包内 AxisMeld-build.json | `db3f9afa54b7d200745e3519dc31443aaa64bc49cc67ebf1dea847e35801155f` |

- 9 项解压后窗口验收通过，含多切割 Q 确认、工具与修改器、连续切换、手势交接、统一键鼠入口及界面。启动身份与工厂设置无异常。
- 安装包和便携包使用相同的 6,585 个清单文件，便携包解压后逐项校验大小、散列和相对路径。安装包拒绝损坏的文件、受保护的目录、其他产品及有文件被占用的安装。重装、升级、快捷方式和卸载检查通过。
- 在一次性目录和测试注册表项下解包 Isolation 的 6,584 个文件，以 Workshop 覆盖升级并逐个比较。13 项新增或内容变化。工作区、工具架、插件、中文工程路径共 4 个模拟用户文件在升级和卸载后散列均相同。卸载清理注册表测试项，未修改当前用户的正式安装。模拟样本只验证文件保留，不代表插件功能验收。

## 实测项目

| 入口与编号 | 核对结果 |
| --- | --- |
| MB-21 | [连续多切割](../development/2026-12-18-consecutive-bends.md)覆盖同一原面两次折切、左右面均带折点。[混合切割](../development/2026-12-18-mixed-strokes.md)覆盖直、折、直连续三次提交与只在接缝一侧拐弯。确认、撤销、重做和独立重开均按原离散点、边及面环核对，旧失败 .blend 可直接回选。 |
| BAR-12 | Maya 2026.2 核对连续与混合切割的 .ma、.mb，另核对快速选择集回写副本的 UUID、成员及建模历史。Ctrl+1 开关和随场景保存的[对象书签](../development/2026-12-17-isolate-members.md)分开。 |
| PR-09、BAR-12 | [3ds Max 命名选择集](../development/2026-12-18-max-named-sets.md)核对同名物体、重名原生组和两次导入。Tide07 工程为 170 个网格，三组分别含 170、57、9 项。检查重开后几何、变换、面角法线、UV、材质及成员。 |
| PR-09 | [共享底座与法线](../development/2026-12-18-shared-objects.md)对照 Max 的 4 对物体、204 个面角。另验 7 个各不相同的法线。原生单端顶点编辑继续受保护，独立副本和唯一 transform 的改名可以回写。 |

工程验证、原生软件重开和 EXE/ZIP 的发布验收分开进行。仅将实际执行的项目列为已验证。自动结果不会代填网页中的人工状态。

## 使用范围

本版为 Blender 5.4 Alpha 基础上的未签名试用构建，未启用 OptiX。仅导入可信工程。Max、Maya 仍需另装对应软件。此版本原生导入遇到实例会提示展开，原件回写保留已有共享关系。跨路径外部引用、需要授权的插件、复杂布尔和交叉切割、数位板及多屏操作仍需按工作环境验证。图形任务串行，保留[历史中断记录](2026-12-16-endurance-risk.md)。

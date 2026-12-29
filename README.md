# AxisMeld

**Maya-style modeling workflow, built on Blender.**

<p align="center">
  <a href="https://angelhob.github.io/AxisMeld/media/intro/?v=en-short&amp;edition=4"><img src="https://raw.githubusercontent.com/AngelHob/AxisMeld/gh-pages/media/intro/poster-en.jpg?maya4" alt="AxisMeld · Same keys. Same feel?" width="680"></a><br>
  <strong>Keep your Maya habits and explore Blender’s open-source ecosystem.</strong><br>
  <strong>English</strong>　<a href="https://angelhob.github.io/AxisMeld/media/intro/?v=en-short&amp;edition=4">▶ 1 min comparison</a> · <a href="https://angelhob.github.io/AxisMeld/media/intro/?v=en-long&amp;edition=4">▶ 10 min demo and roadmap</a><br>
  <strong>中文</strong>　<a href="https://angelhob.github.io/AxisMeld/media/intro/?v=zh-short&amp;edition=4">▶ 1 分钟看双视窗差异</a> · <a href="https://angelhob.github.io/AxisMeld/media/intro/?v=zh-long&amp;edition=4">▶ 10 分钟看手感、愿景与路线</a>
</p>

<p align="center">
  Raise one knob in Maya, Maya Workflow Kit 0.35.0 and AxisMeld 0.1.18. Can you still see the whole mixer in the other view?<br>See how we changed Blender’s native tools to keep familiar gestures, including <a href="https://angelhob.github.io/AxisMeld/media/intro/?v=en-long&amp;edition=4&amp;t=180">releasing X mid-drag</a>.<br>
  <sub>AI narration · Chapter 2 of the full English film uses text and music.</sub>
</p>

<p align="center">
  <a href="https://angelhob.github.io/AxisMeld/media/AxisMeld-0.1.9.mp4">0.1.9 · 26 秒演示 · Maya 式选边与 LoopTools</a>
  · <a href="https://www.bilibili.com/video/BV16yS8ztEuN/">在 B 站观看</a>
</p>

AxisMeld 是一个基于 Blender 开发、完全非盈利、自由开源的独立项目。它以 Maya 2026 默认交互为公开基线，在尽量保持 Blender 上游兼容性的前提下，改进快捷键、操作逻辑、热盒、视图导航、建模和 UV 编辑体验。

除继承的 Blender 上游代码和第三方依赖外，AxisMeld 的全部新增代码、测试、构建脚本及项目文档均由 AI 完成；人类负责提出目标、制定需求、进行取舍与最终验收。

AxisMeld 官方版本永久免费，不销售软件，不设置付费功能，也不向维护者分配利润。项目可以接受公开透明、仅用于构建、托管、测试设备和维护成本的捐赠。非盈利是官方项目的运营承诺，不限制用户依据 GNU GPL 将软件用于个人、教育或商业创作。

AxisMeld 与 Blender Foundation、Autodesk 及其产品均无隶属、合作、赞助或官方背书关系。Blender、Autodesk 和 Maya 等名称仅用于事实性说明软件基础及兼容目标。

## 0.1.22 · Windows x64 试用版 · 2026-12-29

**[下载安装包](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-Setup.exe) · [下载便携 ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-preview-windows-x64.zip) · [发布说明与 SHA-256](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-0.1.22-preview)**

[程序与安装器源码](https://github.com/AngelHob/AxisMeld/tree/75b8a83bdd0e502224a0473b580a63bb14c6104c) · [验收与升级记录](https://github.com/AngelHob/AxisMeld/blob/cf8110555341771541835075571099f0ed861946/docs/compatibility/2026-12-29-0.1.22-windows.md) · [下载与反馈](https://angelhob.github.io/AxisMeld/) · [AI 查询最新版本与下载地址](#ai-查询最新版本与下载地址)

> **反馈权限**　为防止有人在反馈中夹带指令，诱导我的 AI 执行恶意代码，目前只有获得授权的用户可以在 GitHub 提交反馈。想深入试用、提交详细反馈的同学，欢迎通过 **QQ 285638030** 私聊我，我会为你开通权限。

**请用工程副本试用，先备份配置。** 在 Maya 布局下保存时，所有带 UV 的本地可写网格会清除接缝标记，包括隐藏、共享和其他场景的网格。UV 坐标保留。需要保留手工标记时，先点击顶栏的 Blender 按钮，用副本保存并重开确认。

- **本次更新**　在「显示 → 抬头显示」打开「组件点选顺序」，可查看逐个点选的点、边、面编号。顶点模式下按 Shift＋右键，选择「按点选顺序排列顶点」或「按顺序配对顶点」。前者固定两端，后者支持反向移动且不焊接。「UV 工具包 → 对齐和捕捉 → 拉直边链」支持等距、原 UV 段长比例和世界段长比例。默认 Vulkan 已通过启动和工程重开。若启动无响应，可在程序目录打开 PowerShell，运行 `.\AxisMeld.exe --gpu-backend opengl` 单次使用 OpenGL。
- **两套个人配置**　按钮显示目标界面。点击 **Blender** 切入原生，点击 **AxisMeld** 返回。专属工具架、热盒和工作区在 `文档/AxisMeld/5.4/config` 下，原生偏好在 `文档/AxisMeld/5.4/blender` 下。首次可读取同版本 Blender 的个人配置，以后独立保存。
- **UV 编辑器**　对象模式下也可按住右键，在热盒左上方选择 UV Shell。确认后进入编辑，Esc 取消。单击靠近相邻壳的面时优先拾取光标下的壳。
- **视窗与热盒**　菜单按实际按钮和当前层中心判定外划方向。摄像机下拉菜单切换视角并保留对象选择，右侧按钮分别用于选择和创建相机。自由视图可调整焦距、裁剪范围。
- **建模**　第二行提供镜像 XYZ 和自动合并。Maya 单组件选择只高亮当前类型，多切割支持按百分比沿边吸附。
- **网格建模**　双击面选择同一网格壳。创建多边形时可以调整视图并右键确认。倒角可用中键逐个调参。关闭线框会同时隐藏软硬边线型。
- **安装与升级**　关闭旧版后运行 `AxisMeld-0.1.22-Setup.exe`，可选择 0.1.21 安装或便携目录升级。单独使用便携版时，完整解压 ZIP 到新目录，再启动 `AxisMeld.exe`。
- **内置 CAD**　从 3D 视图左上角的模式菜单选择 CAD Mode，打开 CAD Tools。曲线、曲面、STEP 和 IGES 均可离线使用，无需另装扩展。 [下载对应源码](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-CAD-Sources.zip)
- **试用范围**　Windows x64 未签名试用版，基于 Blender 5.4.0 Alpha。Intel 与 AMD 渲染、实体手写板和大型工程整班使用仍需实测。 [0.1.8 长测记录](https://github.com/AngelHob/AxisMeld/blob/cf8110555341771541835075571099f0ed861946/docs/compatibility/2026-12-23-018-endurance.md) · [快捷键基线](https://github.com/AngelHob/AxisMeld/blob/cf8110555341771541835075571099f0ed861946/docs/compatibility/2026-12-23-017-keyboard.md) · [本机 MCP 指南](https://github.com/AngelHob/AxisMeld/blob/cf8110555341771541835075571099f0ed861946/docs/compatibility/2026-12-23-017-mcp.md)。MCP 默认关闭，完整权限可以执行任意 Python。

<details>
<summary>0.1.22 下载与解包后的 SHA-256</summary>

| 文件 | 大小（字节） | SHA-256 |
| --- | ---: | --- |
| `AxisMeld-0.1.22-Setup.exe` | 391,341,568 | `1dd454bcdabb79203331c1e0ce4790eadf52b8b2c7b0fe2de6074a6b0fc6ba9b` |
| `AxisMeld-0.1.22-preview-windows-x64.zip` | 390,310,683 | `15d70c2fe20fff41ba20a9038be81691bc49befdbc0ae978263bdbe5a3df238a` |
| `AxisMeld-0.1.22-CAD-Sources.zip` | 13,564,428 | `9ee44119ff77f37f91d7c78348edbc9794b5d48d3d63cdb1a7aa059c54544afc` |
| 解压后的 `AxisMeld.exe` | — | `1f6394c01d38a9d4de7fa1a6510421d91cbcd78740b942a717b9f260197d2367` |

</details>

## AI 查询最新版本与下载地址

通过 GitHub 连接器查询时，可将下列链接直接传给 `github_fetch`。也可用 HTTP GET 读取公开 API。

1. **列出发布记录。** 从 [Releases 第 1 页](https://api.github.com/repos/AngelHob/AxisMeld/releases?per_page=10&page=1) 开始，逐页递增 `page`，直到返回不足 10 条。保留 `tag_name` 以 `axismeld-` 开头、`draft=false` 且 `published_at` 非空的记录。
2. **确定版本号。** 包含预览版（`prerelease=true`），在所有页中选 `published_at` 最晚的一条。报告完整标签和版本号，例如 `axismeld-0.1.22-preview` 对应 **0.1.22 预览版**。仅查正式版时才用 `/releases/latest`，它会跳过预览版。
3. **提取下载地址。** 在同一条记录的 `assets[]` 中按 `name` 找到安装包（`*-Setup.exe`）、便携包（`*-windows-x64.zip`）、可选的 CAD 源码包（`*-CAD-Sources.zip`）和各自的 `.sha256` 文件。返回每个附件的 `browser_download_url` 和发布页 `html_url`。缺少附件时注明缺项，不拼接地址或混用旧版文件。

若连接器不支持 `/tags`，可用 [Git 引用查询](https://api.github.com/repos/AngelHob/AxisMeld/git/matching-refs/tags/axismeld-) 核对标签与源码。标签顺序不能确定发布时间。API 受限时，可在 [GitHub Releases](https://github.com/AngelHob/AxisMeld/releases) 核对发布时间和 **Assets**。

## 开发入口

**[从现有代码继续开发](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/CONTRIBUTING.md)** · [最新开发分支](https://github.com/AngelHob/AxisMeld/tree/axismeld/phase-2a) · [进度、可领取任务与验收标准](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/ROADMAP.md) · [六个专业的分工](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-15-team-modules.md)

当前开发在 `axismeld/phase-2a`。请从该分支新建自己的工作分支，提交合并请求时也选择它作为目标。**当前页面位于默认分支 `axismeld/integration`，这里的代码早于 Controls。请从上方链接进入开发分支。** 普通 Python 3.11+ 即可在开发分支根目录运行 `python -B tools/axismeld/quickcheck.py`，先检查菜单分发、模块注册、工具架、场景交换边界、键位及测试目录。拉取和编译步骤见[开发者指南](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/CONTRIBUTING.md)。

## 历史版本 · Selection · 2026-12-18

[安装包](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.18-selection-preview/AxisMeld-2026.12.18-Selection-Setup.exe) · [便携 ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.18-selection-preview/AxisMeld-2026.12.18-selection-preview-windows-x64.zip) · [发布页与 SHA-256](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-selection-preview) · [对应源码](https://github.com/AngelHob/AxisMeld/commit/1842dd792f393fab45f0528762fa4c67974da763) · [验收记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-18-selection-acceptance.md)

**编辑网格与插件**　Ctrl+D 复制所选点、边或面。「编辑网格 → 复制整个物体」保留原物体上的组件选择。原位重叠副本可区分各自的选择集。密集点组使用更紧凑的临时快照。集合页筛选框中可撤销文字，移到空白处可撤销网格。通过「视图 → 网格上下文菜单」使用 LoopTools 等插件的原生菜单。

**原生场景交换**　在对象模式使用「文件 → 导入」和「文件 → 导出全部」。.max、.ma、.mb 由本机授权的 3ds Max 或 Maya 在独立进程内读写，默认原生直传，保留 FBX 备用。只打开可信工程。导入后保留原件，选择「回写到副本」并使用新文件名，可限定只回写选中对象。原生插件、复杂着色和变形动画仍需逐工程核对。

**复制与选择集**　在对象模式中，Ctrl+D 继承对象选择集与隔离书签。Ctrl+Shift+D 创建关联副本，保留网格共享，不自动加入整物体组。点、边、面选择集两种复制均继承。选齐成员后可同步更新、改名和删除，支持撤销。新副本不会取得原件的回写身份。

**实例和外部场景**　经验证的 Maya 和 Max 网格实例可保持共享，完整选择可回写共享顶点和 UV。修改外部引用工程时检查库文件。可见、已加载且可验证的 Max XRef Scene 以起始帧只读预览。支持 Max 物体命名选择集，复杂关系保留提示或退回独立网格。

**多切割**　连续拐弯、跨接缝或接到前一笔折线后可按 Q 提交，并用原组件组回选已验证的成员。

**独立显示与集合**　Ctrl+1 只切换视窗。“显示 → 隔离选择 → 书签 → 为当前对象建立书签”将对象组随场景保存。[Maya 官方说明](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-A15B3808-D3C4-482F-98DD-BC7F45E13A36.htm)中可搜索“书签将与场景”。Selection 只支持整物体书签。可同时勾选多组，分别设置视窗是否自动加载新建或选中的对象。单面多切割转折后可回选原有组件集。大纲能查所属快速选择集，关系编辑器支持对象、组件和姿态骨骼。Maya 直传支持已核对的快速选择集和独立显示书签，回写请用工程副本。

**面板与动画**　姿态和编辑骨架支持持键开环与切换工具，姿态通道名支持多选、复制和打帧。大纲右键切换对象层级和筛选。“创建 → 集”建立快速选择集，“选择”菜单找回。曲线编辑器按变换轴筛选并框显。时间轴 Shift 拖选后右键创建时间书签，标记名中的 `[AM+12f]` 表示 12 帧。热盒可直接打开视图书签、独立显示书签和视口预设列表。

**工作流**　通道名支持 Ctrl 增减、Shift 连选和右键批量操作。时间轴刻度尺 Shift 拖选，附加 Alt 可保留播放头，右键设置播放范围。视窗“显示”菜单提供独立显示书签、上一组回退和对象类型过滤预设。视图书签保存取景，时间轴可找回打开文件时的预览范围。抬头显示有 16 个可接入的选项，新增六项只读信息在各视窗独立开关。

**安装与升级**　基于 Blender 5.4 Alpha，未签名。请先核对校验值，用工程副本试用。安装器默认使用 `%LOCALAPPDATA%\AxisMeld`，记住自选路径。升级前关闭程序。旧版可手工选择原目录。Windows 应用列表可卸载，保留个人文件。便携版解压到空目录运行 `AxisMeld.exe`。[安装说明](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-17-windows-upgrade.md) · [此前长测中断记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-endurance-risk.md)

- **渲染器**　帮助左侧显示当前引擎。点击菜单第一行“使用渲染器”切换引擎，F6 渲染菜单提供同一列表。接下来是当前帧、动画、查看结果、设置，再按场景导出、灯光、着色器、体积、实用工具排列。
- **建模**　多切割预览边和落点，切换工具提交已放置的切口。右键菜单划过 UV 后可直接回划到物体模式。工具架分隔线支持右键移除。
- **帮助**　在网格编辑模式搜索 `mesh.subdivide` 可找细分操作。反馈打开公开 GitHub Issue 编辑器。粘贴图片时即会上传，请勿粘贴私密内容。
- **制作流程**　含剪辑工作区恢复、分量关键帧、分数帧率交换和特殊路径贴图修复。可从[自制示例](https://github.com/AngelHob/AxisMeld/tree/axismeld/phase-2a/tools/axismeld/examples/tide07)生成工程并独立验证。

<details>
<summary>Selection 下载和解包后的 SHA-256</summary>

- `AxisMeld-2026.12.18-Selection-Setup.exe`　`3fa1f5d1f80100cd4dee92b9cdfad5e47fd480df1a8b64621f1a1618477ed97b`
- `AxisMeld-2026.12.18-selection-preview-windows-x64.zip`　`b86e2c617e7397c3b1b30b67baad5cb720d46c26f98fd40d6222d7e91cefadf6`
- `AxisMeld.exe`　`13c1a4d63ee6f420a1d7ad7f0800cc4b4f3c4946e33cd44ac50a97b9a2962472`

</details>

[历史版 Assembly](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-assembly-preview) · [复制与原生交换验收](https://github.com/AngelHob/AxisMeld/blob/b07a172c519bb0d9dc1d4f6db8c0391567e73b53/docs/compatibility/2026-12-18-assembly-acceptance.md)

[历史版 Workshop](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-workshop-preview) · [原生选择集和多切割验收](https://github.com/AngelHob/AxisMeld/blob/f99a9df04941e0a6abd84214091f30f3833c5b54/docs/compatibility/2026-12-18-workshop-acceptance.md)

[历史版 Isolation](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.18-isolation-preview) · [独立显示验收](https://github.com/AngelHob/AxisMeld/blob/393a69c38b10691ebede033191145df962597bd2/docs/compatibility/2026-12-18-isolation-acceptance.md)

[历史版 Groups](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-groups-preview) · [集合与热盒说明](https://github.com/AngelHob/AxisMeld/blob/488cca6c3491a30f711bd330160b7b982364b1db/docs/compatibility/2026-12-17-groups-acceptance.md)

[历史版 Sets](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-sets-preview) · [组件选择集说明](https://github.com/AngelHob/AxisMeld/blob/3ad9c5e4ebd3c44ec44f10e364c3dc6baaf3dbc6/docs/compatibility/2026-12-17-sets-acceptance.md)

[历史版 Panels](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-panels-preview) · [面板与动画说明](https://github.com/AngelHob/AxisMeld/blob/87749191424a31c61e7804a2e98546c947ab9c06/docs/compatibility/2026-12-17-panels-acceptance.md)

[历史版 Workflow](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-workflow-preview) · [工作流说明](https://github.com/AngelHob/AxisMeld/blob/710a6b51507efb07028fc83f5a8666a6478cee03/docs/compatibility/2026-12-17-workflow-acceptance.md)

[历史版 Direct](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-direct-preview) · [原生交换说明](https://github.com/AngelHob/AxisMeld/blob/9bbc330f78f96734975b8ae97c39b30e94956427/docs/development/2026-12-17-direct-scenes.md)

[历史版 Max2](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-max2-preview) · [原 FBX 交换记录](https://github.com/AngelHob/AxisMeld/blob/9fbdafa344f314bfb2f4f0de06edf144685835ef/docs/development/2026-12-17-max-exchange.md)

### 历史版本 · Studio

[安装包](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.17-studio-preview/AxisMeld-2026.12.17-Studio-Setup.exe) · [便携 ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.17-studio-preview/AxisMeld-2026.12.17-studio-preview-windows-x64.zip) · [发布页与 SHA-256](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.17-studio-preview) · [对应源码](https://github.com/AngelHob/AxisMeld/commit/4b59bbc1b1fd0e620770ec3b10ee537b99320d4a) · [验收记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-17-studio-acceptance.md)

### Endurance

**试用提醒**　一次并行图形测试期间 Windows 超时重启，原因尚未确定。随后两次独立的一小时复测通过。请先用完整的工程副本验证。[长测中断与复验边界](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-endurance-risk.md)

[Windows 安装包](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-endurance-preview/AxisMeld-2026.12.16-Endurance-Setup.exe) · [免安装 ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-endurance-preview/AxisMeld-2026.12.16-endurance-preview-windows-x64.zip) · [安装说明](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-installer.md)

[发布页及 SHA-256](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-endurance-preview) · [对应功能提交](https://github.com/AngelHob/AxisMeld/commit/0968ef00910328104e7e12048e3dc7d6b935a796) · [校验值和验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-endurance-acceptance.md) · [键位速查](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-15-windows-pilot.md)

**两种方式任选一种。** 安装器未做代码签名。下载后请先核对发布页同名 `.sha256` 文件。安装到新的目录，桌面快捷方式可选。ZIP 完整解压后也能直接使用。两种安装方式使用同一份程序与资源。保留旧版目录和个人设置。

<details>
<summary>Endurance 下载和解包后的 SHA-256</summary>

- `AxisMeld-2026.12.16-Endurance-Setup.exe`　`0fabedb49309bd329d0dfc668c0b199ac34fceb189ceb70405a52758fab2406b`
- `AxisMeld-2026.12.16-endurance-preview-windows-x64.zip`　`c25e2c60fad4616ce8c3f2951f8379f600fdf77b0c07f613230d1de02402e9b2`
- `AxisMeld.exe`　`04be4b6815ca459d944a9bf929a60563217cd7e0011f6e996b52b07917c533e4`

</details>

**连续切换工具**　W 还没松开就按 E，会切到旋转。两键松开的先后顺序不影响结果。移动、旋转和缩放预览可直接按下一个工具键确认，正拖动手柄时先松开鼠标。热盒尚未执行命令时，切出窗口会收起热盒。[按键与热盒](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-queued-tools.md)

**保留浮窗内容**　在 UV 工作区关闭一扇浮窗，回到常规后，原来的浮窗仍在各自的位置显示固定图像和文本。[浮窗恢复](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-workspace-identity.md) · [连续编辑测试方法](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-tool-endurance.md)

**用套索选择**　按住 Q，用左键向右划出套索工具。按住 Shift 拖动切换选中状态，Ctrl 减选，Ctrl＋Shift 添加。移动、旋转、缩放使用备用套索时沿用同一规则。[套索与框选](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-tool-qa.md)

**看底部提示**　把指针移到工具箱、工具架、顶栏或视图按钮上，底栏会显示当前操作。即使关闭浮动提示也能查看。切回视窗可查看当前工具与拖动方式。[帮助与反馈](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-status-help.md)

**打开工程后查看警告**　打开主工程并自动切到 AxisMeld 默认工作区后，仍能看到 Blender 的原生报告弹窗。若提示链接缺失，先核对主文件和库的版本，再决定是否另存副本。也可以从底部“信息”查看记录。[打开文件后的报告](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-open-reports.md)

**保留工具架与布局**　同时运行多个 AxisMeld 时，若另一个实例先保存了工具架，请重新加载后再编辑。重复选择“恢复上次布局”时，相同布局不再生成副本。不同布局仍保留，`Maya.Stage` 等自定义名称按原文显示。[工具架保存](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-shelf-qa.md) · [工作区恢复](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-workspace-stability.md)

**Windows 崩溃报告**　默认只保留在本机。在“偏好设置 → 系统 → 网络 → 崩溃报告”可以打开报告目录、授权或撤销。只有主动授权并允许联网时，程序才可用你的 GitHub 账号自动创建公开 Issue。报告包含版本、故障类别和近期可识别的操作，不发送工程、文件路径、命令参数或原始日志。[内容和限制](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-crash.md)

**工具拖选**　普通启动后按 W、E、R 或选择组合变换工具，从空白处左拖框选。松开后继续用原工具。默认 Shift 切换、Ctrl 减选、Ctrl＋Shift 添加。[手柄和备用工具](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-tool-select.md)

**浮窗与工作区**　如果分类和视图已合并，请先点同组的 **3D 视图**，再把相邻的分类页签拖到右侧栏，看到预览后松开。按 Esc 可取消。从浮窗拖动侧栏分类的页签或单页拖手，移到原侧栏或隐藏时的右边缘，出现预览后松开。顶部工作区菜单里的工程改名进入单独对话框。菜单集只列建模、绑定、动画、特效、渲染，旧配置的自动选择按实际生效项显示。[拖回侧栏](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-redock.md) · [工作区菜单](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-workspace-popup.md)

**脚本可继续同步渲染。** Render 版已修复 Windows 界面中同步执行 `bpy.ops.render.render()` 时可能触发断言并退出的问题。调用完成后仍能直接读取结果，无需改为异步。保留 F6 渲染菜单、顶部渲染按钮、Ctrl＋Enter 以及原生 Blender 键位的 F12。[渲染上下文与复测](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-render-context.md)

**仍在用 Focus 或 Layers 时**　请先保存工程。若暂不升级，可在后台运行脚本，或在界面中使用 `bpy.ops.render.render('INVOKE_DEFAULT')` 并等待作业完成。升级时把完整 ZIP 解压到另一个目录。

**选择集合成员**　在对象模式打开通道盒下方的层编辑器。单击集合名称左侧图标，选择当前视图中可见且可选的成员，包括子集合。按住 Shift 单击可追加。没有可选成员时保留原选择。[成员选择](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-layer-members.md)

**添加或移除选中对象**　点集合行眼睛左侧的小菜单。添加会保留其他集合归属，移除只断开当前集合的直接链接。若对象即将失去某场景的最后一条归属，会先链接到该场景的根集合。[集合归属](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-layer-edit.md)

**请用工程副本试用。** 这里沿用 Blender 多集合。改动随工程保存，可能改变共享该集合的其他场景和渲染结果。

**在侧栏接着操作**　结束输入后，把鼠标留在右侧通道盒、属性编辑器或建模工具包，轻按 Q、W、E、R 选择或变换，按 Ctrl+Y 重做场景操作。对象、网格、骨架和姿态模式中可用 Ctrl+A 切换通道盒与属性编辑器。改绑后使用当前视图实际启用的键位。[侧栏焦点与例外](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-sidebar-focus.md)

**用底部搜索命令**　选中网格并进入编辑模式，点底部“搜索命令”查找“细分”。结果随同窗 3D 视图的模式变化。没有 3D 视图时沿用原生状态栏搜索。Python 控制台和信息仍可分别打开独立窗口。[搜索范围](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-status-search.md)

**编辑框内保留文字操作**　输入名称或数字时，Ctrl+A 选择框内文字，Ctrl+Y 和 Ctrl+Shift+Z 只重做框内输入。原生侧栏和其他编辑器沿用原有操作。

**批量改同一通道**　在对象模式多选物体，单击右侧通道盒的平移、旋转或缩放数值框，输入新值后确认。所有可编辑的选中项会使用这个值。只改活动物体时，按住 Alt 单击数值框，再松开 Alt 输入。只查看数值或按 Esc 取消不会批量写入。[录入和拖动的区别](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-channel-input.md)

**打开工具设置**　双击左侧六个基础工具或最近工具格。单击最近工具格只激活工具，不重复上次编辑。[工具箱](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-toolbox.md)

**逐帧查看**　时间轴的前一帧、后一帧每次只移动一帧。需要按秒或多帧跳转时，在播放选项中使用步长旁的两个按钮。[时间轴](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-frame-step.md)

**保存个人布局**　在顶部工作区菜单选择“UV 编辑”等预设，调整分区、页签和浮窗，再选“另存工作区…”。换工程后从“我的工作区”打开。要把这次调整写回原记录，选“更新已保存的工作区”。正常退出保存的最近布局与命名副本分开。[工作区与恢复规则](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-workspaces.md)

**查看选中项**　在 3D 视窗按 Ctrl+A 打开属性编辑器，按对象类型查看形状、数据、材质或骨骼。再次按键返回通道盒和层。“在新窗口打开属性编辑器”保留完整原生属性。[属性页签](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-property-tabs.md)

<details>
<summary>上一版 Interaction · 安装包、ZIP 和校验值</summary>

[Windows 安装包](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-interaction-preview/AxisMeld-2026.12.16-Interaction-Setup.exe) · [免安装 ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-interaction-preview/AxisMeld-2026.12.16-interaction-preview-windows-x64.zip) · [安装说明](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-16-installer.md)

[发布页及 SHA-256](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-interaction-preview) · [对应功能提交](https://github.com/AngelHob/AxisMeld/commit/67ead6efccade7165492116343e9f96ccf694eba) · [校验值和验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-interaction-acceptance.md) · [键位速查](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/development/2026-12-15-windows-pilot.md)

- `AxisMeld-2026.12.16-Interaction-Setup.exe`　`fe7cefd5dd5ad3188ec5c8ed141cfcac27c27db630213e498c352612d291a6ec`
- `AxisMeld-2026.12.16-interaction-preview-windows-x64.zip`　`4c3b0c571d33c1490d7f29272ab4b18e17ab2dbd318eb420e43169742a782b8a`
- `AxisMeld.exe`　`6f5c7b115243e2bef2feb6c8cace7ba2faf4ab2d6ad86bab21a2993ec49ac738`

</details>

[Redock](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-redock-preview) · [对应提交](https://github.com/AngelHob/AxisMeld/commit/2fbf6ec9b1e864d97ce8e19d8532704833a8891f) · [同组页签拖回侧栏](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-redock-acceptance.md)

[Crash · 安装器与崩溃报告](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-crash-preview) · [验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-crash-acceptance.md)

[Render · Cycles 界面同步渲染](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-render-preview) · [对应提交](https://github.com/AngelHob/AxisMeld/commit/75eb178131d6c040aa048f6e5a7a12ec629700d1) · [验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-render-acceptance.md)

[层编辑器与集合归属](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-layers-preview) · [对应提交](https://github.com/AngelHob/AxisMeld/commit/3e40d2bfcd16f01c11acb76bf2ad471ca7b52125) · [验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-layers-acceptance.md)

[侧栏焦点与底部命令搜索](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-focus-preview) · [对应提交](https://github.com/AngelHob/AxisMeld/commit/64f244625140654961b6e723c3f6aa757fa8201a) · [验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-focus-acceptance.md)

[通道盒、工具箱与时间轴](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-channels-preview) · [对应提交](https://github.com/AngelHob/AxisMeld/commit/a489c05cf961249191f74fd3a8288b0cfc5c9d88) · [验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-channels-acceptance.md)

[个人工作区与属性页签](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-workspaces-preview) · [对应提交](https://github.com/AngelHob/AxisMeld/commit/29c2b04857ef653143a3458b532afd9c4b821dc0) · [验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-workspaces-acceptance.md)

[视口显示、停靠与工具架](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.16-continuity-preview) · [对应提交](https://github.com/AngelHob/AxisMeld/commit/38778c0c8f4b0e2def5dca52dc0c58005c7edc2d) · [验证记录](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-12-16-continuity-acceptance.md)

“显示 → 视口”控制当前视图的多边形、摄像机、灯光、栅格、操纵器和选择亮显。菜单与热盒共用隔离成员操作。工具架编辑器可以左右移动整页。收拢大纲时优先保留主视图的高度。

**安装或完整解压后，双击 `AxisMeld.exe`。** 全新配置默认进入 Maya 布局与键位。升级时沿用上次保存的操作方式。简体中文可在左上角菜单 → Preferences → Interface → Language 设置。基于 Blender 5.4 Alpha，请用工程副本试用。

在主窗口顶栏点击 **Blender** 切到原生界面，点击 **AxisMeld** 返回。偏好设置的“界面 → 显示”也保留这两个入口。两边共享工程，独立保存偏好。关闭自动保存时，请在退出前手动保存需要保留的偏好。

- **窗口与工具架**　拖动页签或整组，支持边缘停靠、浮窗和回并。每个页签保留自己的视角。工具架可中键拖入、右键移除、插入分隔线，齿轮按页恢复最后一次移除。
- **视图与操作**　上排菜单、下排按钮。方向、轴心、吸附和衰减使用原生控件，保留当前名称和下拉菜单。模式菜单和编辑器在“面板”中，常用界面开关在左上角菜单。Ctrl+1 在当前视图独立显示物体，编辑模式暂不能单独隔离选中的面。
- **工具切换**　已落段的多切割可按 Q 确认并切回选择，Esc 取消预览。拖动操纵器时先松鼠标。3D 视窗轻按空格切四视图，长按打开热盒，F2～F6 切换菜单集。
- **场景交换**　本机授权 Maya 用于 .ma 和 .mb，授权 3ds Max 用于 .max，均需要相应的 FBX 插件。仅导入可信文件，复杂节点和材质可能无法完整往返。

[工作交接](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/HANDOFF.md) · [构建与交付](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/BUILD_AND_DELIVERY.md) · [已知问题](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/CURRENT_ISSUES.md) · [修改日志](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/CHANGELOG.md) · [下载与反馈](https://angelhob.github.io/AxisMeld/)

## AxisMeld project statement

AxisMeld is an independent, completely non-profit, free and open-source project based on Blender. It aims to provide Maya-style hotkeys, interaction logic, hotbox, viewport navigation, modeling, and UV editing workflows while remaining maintainable against Blender upstream.

Except for inherited Blender upstream code and third-party dependencies, all AxisMeld-specific code, tests, build scripts, and project documentation are produced by AI. Humans define the goals and requirements, make product decisions, and perform final review and acceptance.

Official AxisMeld releases are free of charge, contain no paid features, and distribute no profit to maintainers. Transparent donations may only cover infrastructure, hosting, test hardware, and direct maintenance costs. This operating commitment does not restrict personal, educational, or commercial use permitted by the GNU GPL.

AxisMeld is not affiliated with, endorsed by, sponsored by, or an official release of the Blender Foundation or Autodesk.

## Current Windows preview · AxisMeld 0.1.22

[Windows x64 installer](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-Setup.exe) · [Portable ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-preview-windows-x64.zip) · [Release notes and checksums](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-0.1.22-preview) · [Application and installer source](https://github.com/AngelHob/AxisMeld/tree/75b8a83bdd0e502224a0473b580a63bb14c6104c) · [CAD source](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-CAD-Sources.zip) · [Latest release via API](#ai-查询最新版本与下载地址)

**Use a project copy and back up your settings.** Saving with the Maya layout clears seam flags on writable local meshes with UV maps, including hidden meshes, shared meshes and meshes in other scenes. UV coordinates are preserved. Switch to the Blender compatibility interface before saving to keep hand-marked seams, then reopen a copy to confirm.

This preview numbers individual vertex, edge and face picks in the active mesh. Enable Component Pick Order in Display → Heads Up Display. In vertex mode, Shift-right-click to arrange points with fixed ends or match pairs without welding. UV Toolkit → Align and Snap → Straighten Chain preserves the endpoints and offers even, UV-length and world-length spacing. The default Vulkan window opened and reloaded the project after Windows desktop composition recovered. If startup stalls, run `.\AxisMeld.exe --gpu-backend opengl` in PowerShell from the program directory to use OpenGL for one session.

In the UV Editor, hold the right mouse button and choose UV Shell, including from Object Mode. Press Esc to cancel. Set the Multi-Cut percentage and hold Shift to snap along an edge. Click inside a face to select its shell even near a neighboring shell. Choose a camera without changing the current selection or create one from your framing. Double-click a face to select its shell. Navigate while creating a polygon and right-click to finish. Adjust bevel parameters by dragging with the middle mouse button. Wireframe visibility also controls the hard and soft edge styles. See the [0.1.22 checks](https://github.com/AngelHob/AxisMeld/blob/cf8110555341771541835075571099f0ed861946/docs/compatibility/2026-12-29-0.1.22-windows.md) and the separate [0.1.8 endurance report](https://github.com/AngelHob/AxisMeld/blob/cf8110555341771541835075571099f0ed861946/docs/compatibility/2026-12-23-018-endurance.md).

Close AxisMeld before using the installer to upgrade an installed or portable 0.1.21 copy in place. For a separate portable copy, extract the Windows x64 ZIP to a new folder and run `AxisMeld.exe`. Both packages include offline CAD. Open the mode menu at the top left of the 3D Viewport, choose **CAD Mode**, then open **CAD Tools** to work with curves, surfaces, STEP and IGES. Local MCP is disabled by default. Full access allows arbitrary Python execution.

This unsigned preview is based on Blender 5.4.0 Alpha. The packaged GPU kernels match 0.1.21. Previous CUDA and OptiX render checks used an RTX 4090 on 0.1.11. Intel and AMD hardware renders, pen input and full-shift production work still need testing.

<details>
<summary>Earlier preview history and operating notes</summary>

In Endurance, pressing E while W is still down selects Rotate. Releasing W and E in either order keeps Rotate active. Closing a floating editor in one workspace preserves the pinned images and text in the other workspace.

Interaction shows contextual help in the status bar even with tooltips off. With the Lasso tool, Shift toggles selection, Ctrl subtracts, and Ctrl+Shift adds. If another running copy saves the shelf, reload it before retrying your edit. Restoring the same layout again keeps the current workspace. Use a project copy while evaluating this Blender 5.4 Alpha preview.

When opening a file switches to the default AxisMeld workspace, Blender's report popup remains visible after the switch. If it reports missing linked data, check the main file and library versions before saving.

If a detached panel and the 3D view share a tab group, select the 3D view and drag the neighboring panel tab onto its sidebar. Press Esc to cancel.

Choose the [Windows installer](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-endurance-preview/AxisMeld-2026.12.16-Endurance-Setup.exe) or the [portable ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-2026.12.16-endurance-preview/AxisMeld-2026.12.16-endurance-preview-windows-x64.zip). The installer is unsigned. Check the matching SHA-256 file before use. Install or extract to a new folder and start **AxisMeld.exe**. Crash reports stay local by default. Automatic public GitHub Issues require separate authorization and network access. The Maya layout and keymap are active on first launch. To access the original workspaces, choose **Blender Compatibility** from the top-left menu → Preferences → Interface → Display. Return via Edit → Preferences → Interface → Display → AxisMeld (Maya). Save preferences to keep your choice across restarts.

The Render preview fixed an exit during synchronous Cycles rendering in the Windows UI. Existing calls to `bpy.ops.render.render()` can stay synchronous. If you still use the Focus or Layers build, save your work and run the script in background mode or wait for an asynchronous render to finish before reading the result.

In Object Mode, click the icon to the left of a collection name to select visible, selectable members. Shift-click to extend the selection. Use the menu next to the eye to add or remove selected objects. Blender supports multiple collection memberships. Changes persist in the file and can affect shared scenes and rendering. Try this on a copy.

After you finish typing, you can keep the pointer over the Channel Box, Attribute Editor or Modeling Toolkit. Tap Q, W, E or R to switch tools, or Ctrl+Y to redo a scene edit. Ctrl+A switches panels in Object Mode, mesh and armature Edit Mode, and Pose Mode. While typing, Ctrl+A selects the field text and Ctrl+Y redoes a text edit. Custom viewport bindings still apply. Search Commands in the status bar uses a visible 3D Viewport in the same window when available. The Python Console and Info buttons open separate windows.

In Object Mode, type a transform value in the Channel Box to set the same value on all editable selected objects. Alt-click the field to edit only the active object. You can release Alt before typing. Press Esc to cancel.

Double-click a primary tool or the last used tool in the Toolbox to show its settings. The Timeline steps one frame at a time. Open Playback Options to jump by your configured interval.

Use the workspace menu to choose a preset, arrange tabs and floating windows, then select **Save Workspace As…**. Reopen it from **My Workspaces** in another project. Choose **Update Saved Workspace** to keep further changes. In the 3D Viewport, Ctrl+A switches between the Attribute Editor and the Channel Box and layers.

</details>

## Phase 0 status (historical)

AxisMeld `0.1.0-dev` has a verified Windows 11 x64 Release build based on Blender commit
`18d84097b4f859582afdec57eece2ae880371adc`. Phase 0 retains the compatibility filename
`blender.exe`, identifies the running product as AxisMeld, and stores development preferences under
the adjacent `portable` directory. The three focused identity and isolation tests pass.

## Phase 1 input foundation

The bundled **AxisMeld Maya 2026** keymap preset is available under **Edit → Preferences → Keymap**.
It covers Q/W/E/R tools, F8–F11 mesh component modes, A/F framing, Alt+mouse navigation and
4/5 shading in the 3D View, with separate studio/user JSON overrides and conflict diagnostics.
These are adapted Blender behaviors, not full Maya parity. Other editors inherit Industry
Compatible bindings. [Activation, mapping differences and profile format](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/maya-mapping/phase-1.md).

## Phase 1.1 transform-axis interaction

In the Maya preset, click a Move/Rotate/Scale single-axis handle to keep it selected, then
middle-drag in empty viewport space. Native transform operators retain confirmation, cancellation
and undo; direct handle dragging and Alt navigation remain available. Axis state is transient and
viewport-local. [Usage and manual acceptance checklist](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/maya-mapping/phase-1-1.md).
Real simulated-event tests cover object transforms, repeated drags, cancellation/undo, mesh editing,
tool/mode changes and preset isolation. Physical mouse feel and reported stutter still need user acceptance.

## Phase 2B Maya-style hotbox

The opt-in AxisMeld Maya 2026 preset now has a native Space hotbox in the 3D View WINDOW for
Object and mesh Edit Mode. A short tap toggles single/quad view; hold shows the actual Common,
Current Pane, center and Modeling rows. The three center mouse buttons default to a seven-direction
view marking menu. Click/drag submenus, session-only Recent Commands, display style/transparency,
row visibility and per-button menu mappings are connected. Preferences and Hotbox Controls share
the same validated settings model; user differences are atomically stored in `hotbox_user.json`
without changing schema-1 keybindings. [Scope and manual acceptance](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/phase-2b-manual-test.md).

Subsequent batches added tool/context hotboxes, modeling command mappings, companion menus,
native modeling groups and a Rigging workspace. Unsupported Maya actions remain disabled;
menu visibility does not claim algorithm parity. See the current [roadmap](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/ROADMAP.md)
and [issues](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/CURRENT_ISSUES.md). Physical handfeel, production deformation quality and
broader display/plugin coverage remain separate manual acceptance work.

---

## Upstream Blender information

<!--
Keep this document short & concise,
linking to external resources instead of including content in-line.
See 'release/text/readme.html' for the end user read-me.
-->

Blender
=======

Blender is the free and open source 3D creation suite.
It supports the entirety of the 3D pipeline—modeling, rigging, animation, simulation, rendering, compositing,
motion tracking and video editing.

![Blender screenshot](https://code.blender.org/wp-content/uploads/2018/12/springrg.jpg "Blender screenshot")

Project Pages
-------------

- [Main Website](https://www.blender.org)
- [Reference Manual](https://docs.blender.org/manual/en/latest/index.html)
- [User Community](https://www.blender.org/community/)

Development
-----------

- [Build Instructions](https://developer.blender.org/docs/handbook/building_blender/)
- [Code Review & Bug Tracker](https://projects.blender.org)
- [Developer Forum](https://devtalk.blender.org)
- [Developer Documentation](https://developer.blender.org/docs/)


License
-------

Blender as a whole is licensed under the GNU General Public License, Version 3.
Individual files may have a different but compatible license.

See [blender.org/about/license](https://www.blender.org/about/license) for details.

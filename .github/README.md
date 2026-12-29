# AxisMeld

基于 Blender 的 Maya 风格建模工作流，免费、非盈利、自由开源。

<p align="center">
  <a href="https://angelhob.github.io/AxisMeld/media/intro/?v=zh-short&amp;edition=4"><img src="https://raw.githubusercontent.com/AngelHob/AxisMeld/gh-pages/media/intro/poster.jpg?maya4" alt="AxisMeld · 同一个 Ctrl + 1，手感差在哪？" width="680"></a><br>
  <strong>让 Maya 用户保留操作习惯，自由使用 Blender 的开源生态。</strong><br>
  <strong>中文</strong>　<a href="https://angelhob.github.io/AxisMeld/media/intro/?v=zh-short&amp;edition=4">▶ 1 分钟看双视窗差异</a> · <a href="https://angelhob.github.io/AxisMeld/media/intro/?v=zh-long&amp;edition=4">▶ 10 分钟看手感、愿景与路线</a><br>
  <strong>English</strong>　<a href="https://angelhob.github.io/AxisMeld/media/intro/?v=en-short&amp;edition=4">▶ 1 min comparison</a> · <a href="https://angelhob.github.io/AxisMeld/media/intro/?v=en-long&amp;edition=4">▶ 10 min demo and roadmap</a>
</p>

<p align="center">
  在 Maya、Maya Workflow Kit 0.35.0 和 AxisMeld 0.1.18 里拉高同一颗旋钮。左边隔离后，右边还能看见整机吗？<br>长片再看<a href="https://angelhob.github.io/AxisMeld/media/intro/?v=zh-long&amp;edition=4&amp;t=180">拖动途中松开 X 的一刻</a>，讲清为什么要改 Blender 原生工具，以及接下来的开发路线。<br>
  <sub>AI 旁白 · 英文长片第 2 章由字幕和配乐讲解。</sub>
</p>

<p align="center">
  <a href="https://angelhob.github.io/AxisMeld/media/AxisMeld-0.1.9.mp4">0.1.9 · 26 秒演示 · Maya 式选边与 LoopTools</a>
  · <a href="https://www.bilibili.com/video/BV16yS8ztEuN/">在 B 站观看</a>
</p>

## 0.1.22 · Windows x64 试用版

**[下载安装包](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-Setup.exe) · [下载便携 ZIP](https://github.com/AngelHob/AxisMeld/releases/download/axismeld-0.1.22-preview/AxisMeld-0.1.22-preview-windows-x64.zip) · [发布说明与 SHA-256](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-0.1.22-preview)**

[下载与反馈](https://angelhob.github.io/AxisMeld/) · [程序源码](https://github.com/AngelHob/AxisMeld/tree/75b8a83bdd0e502224a0473b580a63bb14c6104c) · [版本与升级记录](https://github.com/AngelHob/AxisMeld/blob/cf8110555341771541835075571099f0ed861946/docs/compatibility/2026-12-29-0.1.22-windows.md) · [完整说明](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/README.md)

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

## 项目入口

- [查看 GitHub 反馈](https://github.com/AngelHob/AxisMeld/issues?q=is%3Aissue+label%3Atest-feedback)。
- [当前开发源码](https://github.com/AngelHob/AxisMeld/tree/axismeld/phase-2a)。
- [修改日志](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/CHANGELOG.md)。
- [整体规划与路线图](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/ROADMAP.md) · [当前问题](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/CURRENT_ISSUES.md)。
- [换机开发说明](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/HANDOFF.md) · [复制给 Codex 的接续提示词](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/CODEX_HANDOFF_PROMPT.md)。

开发请使用 **`axismeld/phase-2a`**。默认分支 `axismeld/integration` 仅同步公开入口，代码早于本次试用版。

<details>
<summary>2026-10-11 历史版本的操作与验收记录</summary>

首次为 Blender 键位与 Layout；在 Edit → Preferences → Keymap 选择 **AxisMeld Maya 2026**，再切 Modeling 或 Rigging。仅将热盒下方伴随列表及其级联普通行高设为 18 逻辑像素（100% 界面缩放），Options 宽 18、细分隔 4.5；文字、图标、列宽和留白沿 18/24 的局部比例同步，高 DPI 保持 Blender 界面缩放规则；周围方向按钮、四视图间隔、主热盒栏及普通原生菜单保持原尺寸。完整条目、底部避让和说明无空间时隐藏的规则保持，不折叠、不滚动，不随窗口继续缩小。公开目录 345 项（当前 331、历史 14），47 项仅历史已测，当前初始未测 284、全表初始未测 298；最新标记 GU-28。既有编号与人工结果保持，自动化不替用户勾选。新算法继续暂停。

6 组 42 项相关 Python、2 组 114 项原生、3 组既有 GUI 回归与 1 组本批列表几何验证通过；源码/native `f72fb413ba9c16f41c453dde98469ef1933285c1`。匿名下载、干净解压及工厂启动已核验；[验收](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-10-11-18px-companion-acceptance.md)与[快照](https://github.com/AngelHob/AxisMeld/blob/axismeld/phase-2a/docs/compatibility/2026-10-11-18px-companion-preview-snapshot.json)保存实际范围和指纹。本批 Pages `b448822d223e` 的 6 个公开资源逐字节核验通过。

建模顶栏保留 7 项，Vertex / Edge / Face 位于 Edit Mesh 内；原生工具、插件入口和右侧参数齿轮保留。灰色项可能表示当前上下文不满足条件或尚未适配，悬停查看原因；开发预览版仍需人工测试。

Rigging 工作区采用 Modeling 的三栏布局，Skeleton / Skin 保留 Maya 的 82 条功能和 33 个 Options（其中已适配 2 条一次性权重操作及其 Options），并收纳 Blender 原生骨架、绑定、权重与姿态功能。旧文件可用顶部 + → General → Rigging 添加；新增 Skin 人工验收 RG-15 至 RG-20；RG-07 至 RG-14 仍待测。

Rigify 默认内置，无需安装或启用插件。通过 Add → Armature → Rigify Meta-Rigs 创建骨架，设置位于 Edit → Preferences → Animation → Rigify；外部 Feature Sets 保持用户选择。

</details>

AI 完成开发和自动验证后发布试用版，再根据 [GitHub Issues](https://github.com/AngelHob/AxisMeld/issues) 中的反馈逐项修复。获得权限后可[提交问题或建议](https://github.com/AngelHob/AxisMeld/issues/new?template=axismeld-test.yml)。

AxisMeld 与 Blender Foundation、Autodesk 均无隶属或官方背书关系。软件和衍生源码沿用原开源许可证，许可证随便携包提供。

## Blender 上游说明

<!--
Keep this document short & concise,
linking to external resources instead of including content in-line.
See 'release/text/readme.html' for the end user read-me.
-->

> [!IMPORTANT]
> Cloning from this [GitHub mirror](https://github.com/blender/blender) may cause Git LFS errors. To avoid this, use `GIT_LFS_SKIP_SMUDGE=1` when doing your initial clone.  
> See [the documentation](https://developer.blender.org/docs/handbook/contributing/using_git/clone_update/#github-mirror) for full instructions.

Blender
=======

Blender is the free and open source 3D creation suite.
It supports the entirety of the 3D pipeline—modeling, rigging, animation, simulation, rendering, compositing,
motion tracking and video editing.

![Blender screenshot](https://code.blender.org/wp-content/uploads/2018/12/springrg.jpg "Blender screenshot")

Project Pages
-------------

- [Main Website](http://www.blender.org)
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

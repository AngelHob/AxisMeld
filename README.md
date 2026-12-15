# AxisMeld

**Maya-style modeling workflow, built on Blender.**

AxisMeld 是一个基于 Blender 开发、完全非盈利、自由开源的独立项目。它以 Maya 2026 默认交互为公开基线，在尽量保持 Blender 上游兼容性的前提下，改进快捷键、操作逻辑、热盒、视图导航、建模和 UV 编辑体验。

除继承的 Blender 上游代码和第三方依赖外，AxisMeld 的全部新增代码、测试、构建脚本及项目文档均由 AI 完成；人类负责提出目标、制定需求、进行取舍与最终验收。

AxisMeld 官方版本永久免费，不销售软件，不设置付费功能，也不向维护者分配利润。项目可以接受公开透明、仅用于构建、托管、测试设备和维护成本的捐赠。非盈利是官方项目的运营承诺，不限制用户依据 GNU GPL 将软件用于个人、教育或商业创作。

AxisMeld 与 Blender Foundation、Autodesk 及其产品均无隶属、合作、赞助或官方背书关系。Blender、Autodesk 和 Maya 等名称仅用于事实性说明软件基础及兼容目标。

## 当前开发与接续（2026-12-15）

[Windows x64 预览](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-unified-tools-preview) · [验收记录](docs/compatibility/2026-12-15-unified-tools-acceptance.md) · [源码与校验值](docs/compatibility/2026-12-15-unified-tools-preview-snapshot.json) · [试用指南与键位速查](docs/development/2026-12-15-windows-pilot.md)

最新功能位于 `axismeld/phase-2a`，尚未合入默认分支。完整解压预览包，运行 `blender.exe`，选择 AxisMeld Maya 2026 键位后在 3D 视窗试用。

- [用工具栏或菜单切换](docs/development/2026-12-15-unified-tools.md)时，选中新工具才确认旧编辑。切割已落段可直接右键确认，Esc 取消。新增 [F4 原生动画入口与中文提示](docs/development/2026-12-15-unified-ui.md)，[键位冲突诊断](docs/development/2026-12-15-unified-input.md)读取当前用户和插件配置。
- [拖动操纵器](docs/development/2026-12-15-drag-keys.md)时，先松鼠标再按工具键。按住左键或中键拖动期间，点按或长按工具键都不会中断变换。用菜单和键盘启动的待确认编辑可[直接切换并保留结果](docs/development/2026-12-15-tool-handoff.md)。另见[中文术语对照](docs/development/2026-12-15-maya-terms.md)。
- 在 3D 视窗按 [Shift＋空格最大化或 Ctrl＋空格专注](docs/development/2026-12-15-panel-display.md)，原键还原。轻按空格切换单视图和四视图，长按打开热盒。保留原生资产架入口。
- 本版采用 Blender 5.4 Alpha 基线。生产试用请保留旧版和原件，用项目副本核对。静态样件默认 FBX 导入有索引报错，备用 FBX (.fbx) (Legacy) 已通过同一样件复测。
- 在对象、网格编辑、骨架编辑、姿态模式按 [Ctrl＋A](docs/development/2026-12-15-attribute-channel.md)，切换对象或骨骼属性与右侧“条目”变换栏。Ctrl＋Shift＋A 全选。没有可用属性编辑器时只打开条目，不拆分当前布局。
- 在 3D 视窗按 [F2～F6](docs/development/2026-12-15-menu-sets.md) 依次切到建模、绑定、动画、特效、渲染。打开“视图 → 视窗菜单”，选择 Blender 找回当前模式原菜单，或选择 Maya 恢复跟随工作区。
- 所有菜单平铺。看不到右端着色控件时，将指针放到标题栏空隙，按住 Alt＋中键向左拖，反向拖回。
- 按住 Q 与左键，向右套索、向左绘制选择、向上对称，向下进入选择子环。子环左上框选、左下清空。
- W、E、R 与左键的菜单末行开关右侧工具面板，再次调用会恢复侧栏。快速划过目录可以直达下方列表，停留约 140 毫秒才展开子环。
- 对象模式下取消选择，在空白处按住右键，向下松开全选。上方“完成工具”保留灰项。相机、灯光和其他编辑器的原生右键仍可用。

默认 Blender 键位、Layout 和英文；简中在 Preferences → Interface → Language 选择；Maya 流程选择 AxisMeld Maya 2026 键位后进入 Modeling/Rigging。

[修改日志](docs/CHANGELOG.md) · [路线图](docs/ROADMAP.md) · [接续](docs/HANDOFF.md) · [接续提示词](docs/CODEX_HANDOFF_PROMPT.md) · [构建交付](docs/BUILD_AND_DELIVERY.md) · [公开测试页](https://angelhob.github.io/AxisMeld/)

前批历史证据：[属性导航验收](docs/compatibility/2026-10-29-property-navigation-acceptance.md) · [双语界面验收](docs/compatibility/2026-10-13-bilingual-ui-acceptance.md)。

## AxisMeld project statement

AxisMeld is an independent, completely non-profit, free and open-source project based on Blender. It aims to provide Maya-style hotkeys, interaction logic, hotbox, viewport navigation, modeling, and UV editing workflows while remaining maintainable against Blender upstream.

Except for inherited Blender upstream code and third-party dependencies, all AxisMeld-specific code, tests, build scripts, and project documentation are produced by AI. Humans define the goals and requirements, make product decisions, and perform final review and acceptance.

Official AxisMeld releases are free of charge, contain no paid features, and distribute no profit to maintainers. Transparent donations may only cover infrastructure, hosting, test hardware, and direct maintenance costs. This operating commitment does not restrict personal, educational, or commercial use permitted by the GNU GPL.

AxisMeld is not affiliated with, endorsed by, sponsored by, or an official release of the Blender Foundation or Autodesk.

## Phase 0 status

AxisMeld `0.1.0-dev` has a verified Windows 11 x64 Release build based on Blender commit
`18d84097b4f859582afdec57eece2ae880371adc`. Phase 0 retains the compatibility filename
`blender.exe`, identifies the running product as AxisMeld, and stores development preferences under
the adjacent `portable` directory. The three focused identity and isolation tests pass.

## Phase 1 input foundation

The bundled **AxisMeld Maya 2026** keymap preset is available under **Edit → Preferences → Keymap**.
It covers Q/W/E/R tools, F8–F11 mesh component modes, A/F framing, Alt+mouse navigation and
4/5 shading in the 3D View, with separate studio/user JSON overrides and conflict diagnostics.
These are adapted Blender behaviors, not full Maya parity. Other editors inherit Industry
Compatible bindings. [Activation, mapping differences and profile format](docs/maya-mapping/phase-1.md).

## Phase 1.1 transform-axis interaction

In the Maya preset, click a Move/Rotate/Scale single-axis handle to keep it selected, then
middle-drag in empty viewport space. Native transform operators retain confirmation, cancellation
and undo; direct handle dragging and Alt navigation remain available. Axis state is transient and
viewport-local. [Usage and manual acceptance checklist](docs/maya-mapping/phase-1-1.md).
Real simulated-event tests cover object transforms, repeated drags, cancellation/undo, mesh editing,
tool/mode changes and preset isolation. Physical mouse feel and reported stutter still need user acceptance.

## Phase 2B Maya-style hotbox

The opt-in AxisMeld Maya 2026 preset now has a native Space hotbox in the 3D View WINDOW for
Object and mesh Edit Mode. A short tap toggles single/quad view; hold shows the actual Common,
Current Pane, center and Modeling rows. The three center mouse buttons default to a seven-direction
view marking menu. Click/drag submenus, session-only Recent Commands, display style/transparency,
row visibility and per-button menu mappings are connected. Preferences and Hotbox Controls share
the same validated settings model; user differences are atomically stored in `hotbox_user.json`
without changing schema-1 keybindings. [Scope and manual acceptance](docs/compatibility/phase-2b-manual-test.md).

Subsequent batches added tool/context hotboxes, modeling command mappings, companion menus,
native modeling groups and a Rigging workspace. Unsupported Maya actions remain disabled;
menu visibility does not claim algorithm parity. See the current [roadmap](docs/ROADMAP.md)
and [issues](docs/CURRENT_ISSUES.md). Physical handfeel, production deformation quality and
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

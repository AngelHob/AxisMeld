# Maya 菜单集与 Blender 原生入口并存

2026-12-15。按用户要求，在热盒和键位对齐之后推进界面。保持 [建模归类](2026-09-15-modeling-menu-integration.md)和[绑定工作区](2026-09-17-rigging-workspace.md)的既有范围。用户要求保留所有 Blender 界面，原有内容都能找到。当前阶段只改变入口与导航，保留子级等灰项仍禁用。

## 基线与取舍

目前在 Modeling 使用 AxisMeld Maya 键位时，建模菜单按 Maya 的领域和操作对象组织，复用 Blender 的真实宿主。Rigging 工作区按角色显示 Skeleton 和 Skin，原生骨架、姿态和权重菜单进入子层。原生全局栏和其他工作区保留。这套分组对熟悉 Maya 的人有用，但在当前视窗按 Blender 原路径找功能会遇到不同分组，或需切换工作区才能看回原菜单。此前要求避免添加平行的 Blender Tools 大目录，仍然适用。

## 第一批界面导航

1. 保持现有默认界面。只有原本会重新组织菜单的 3D 视窗在 View 的面板显隐组末尾提供 Viewport Menus 子菜单，中文为“视窗菜单”。同一位置在 Maya 和 Blender 两种状态下均可访问。采用原生单选，选项为 Maya 和 Blender，默认 Maya。无需改键位、换工作区、退出编辑模式或打开另一份文件。
2. 选择 Blender 时，恢复当前模式的原始视窗菜单组、原生菜单体、节点资产与插件回调。停止注入视窗内的 Maya 补充目录、重排与图标装饰。保留全局 File、Edit、Render、Window、Help 和工作区标签，Window 中现有 Maya Menu Sets 导航不受影响。选择 Maya 恢复当前工作区原有分组。切换不新增操作符、热键或常驻工具条。
3. 两套入口都用相同的工作区识别。Modeling 维持原有键位条件，支持旧中文建模名。Rigging 维持既有角色或工作区名识别。其他工作区与编辑器不增加控件。菜单选择由 WindowManager 临时保存，同一会话的相关视窗同步更新。明确提示范围，不写入 .blend、启动文件或个人键位，不改变选择或布局。
4. 在 Maya 的 Skeleton 和 Skin 中，保留每个 Maya 项的层次和相对顺序。将原本被重新分组的三个 Blender 宿主 Edit Bones、Pose、Weights 分别前移到 Joints、IK、Weight Maps 章节标题之后，减少在灰项中寻找原生操作。保持原 ID、模式限制、插件回调和独立 Options。
5. 后续按工作流盘点建模、绑定、动画和编辑器。每次调整以 Blender 原路径、Maya 路径、出现条件、未实现差异和实际调用可达性为依据。优先处理真实缺口和同名歧义，禁止为接近外观删去原生控件、另写一套模拟按钮，或替换用户工作区。

## 验证范围

- 以固定 Blender 基线的顶部菜单和 3D 视窗菜单为参照。逐项核对原生宿主和调用，覆盖建模的模式切换、绑定三类菜单与非目标工作区。检查原菜单体和扩展回调可达，原模式、工作区、选择、键位不变，重复切换无重复入口。
- 在独立 GUI 中展开视图菜单，检查实际的原生单选、双语显示与往返。核对绑定目录的原始条目与 Options 次序，验证已适配项和灰项未因入口移动而改变。保留原有人工结果，单独跟踪本批新手测。
- 可达性结论以核对过的宿主和上下文为限。第三方插件自定义菜单、个人工作区与物理鼠标使用仍需实机确认。

## 视窗里的查找路径

在建模工作区使用 AxisMeld Maya 2026 键位，或者进入绑定工作区。在 3D 视窗的“视图 → 视窗菜单”选择 Maya 或 Blender。全局菜单、Outliner、属性编辑器、N 侧栏和工作区标签仍在原位置。菜单按模式显示。找不到编辑网格命令时先检查是否正在编辑网格。

| 要找的内容 | Maya 分组 | Blender 原生分组 | 对应模式 |
| --- | --- | --- | --- |
| 顶点、边、面菜单及插件入口 | Edit Mesh → Vertex / Edge / Face | Vertex / Edge / Face | 编辑网格 |
| 编辑骨骼 | Skeleton → Joints → Edit Bones | Armature | 编辑骨架 |
| 姿态菜单 | Skeleton → IK → Pose | Pose | 姿态 |
| 权重菜单 | Skin → Weight Maps → Weights | Weights | 权重绘制 |

Joints、IK、Weight Maps 是组标题。对应的原生入口在标题下第一行。普通 Layout 工作区沿用原生视窗，不显示多余的切换项。切回 Maya 时使用同一个“视图 → 视窗菜单”入口。

## 离线保留检查

在包含固定 Blender 上游提交的完整检出中运行 `python -B tools/utils/axismeld_viewport_menu_audit.py`。加上 `--report` 和新文件路径可写出绘制记录的摘要与哈希。脚本用替身上下文核对模式分支、菜单与资产入口、调用属性和扩展回调顺序。它不替代第三方插件的实际运行。实际窗口验证使用 `tests/python/axismeld_hotbox_ui_runner.py` 的 `viewport-menu-switch` 套件，沿两种菜单路径点击同一个注册宿主并检查附加标签。

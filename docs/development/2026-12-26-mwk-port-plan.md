# AxisMeld 开发清单 · 借鉴 MWK 的交互与建模工具

2026-12-26 初稿，共 23 项候选。以下按已交付的范围更新，未勾选项可能只有部分路径。

- [0.1.13](2026-12-27-013-integration.md) 已发布个人菜单模板、智能挤出、智能倒角。05 采用中键连续调参和数字输入，不包含独立的组合轴手柄。
- [0.1.14](2026-12-27-014-integration.md) 已完成 07、08、09 和限定范围的 12，详见[实测记录](../compatibility/2026-12-27-0.1.14-windows.md)。10 仅覆盖两步建模历史的静态网格来源验证。11 的形态键编辑继续保留原保护。
- [0.1.15](2026-12-27-015-integration.md) 以组合手柄、原生点来源和相对形态键为范围。已完成 05、10、11 的限定范围，见[实测记录](../compatibility/2026-12-27-0.1.15-windows.md)。
- [0.1.16](2026-12-27-016-integration.md) 承接已合并的 UV 分支，完成 01、02、13 的拖动临时吸附、画笔采样和原生抓取。见[实测记录](../compatibility/2026-12-27-0.1.16-windows.md)。
- [0.1.17](2026-12-27-017-integration.md) 推进 14、15，增加多参考面移动、受控删点保留位置动画，以及 UV 双击选择和拖放枢轴。见[成品验证记录](../compatibility/2026-12-27-0.1.17-windows.md)。
- [0.1.18](2026-12-27-018-integration.md) 根据 [MWK 0.35.0 的独立对照](2026-12-27-018-mwk-comparison.md)扩展面输出选项、Quad Draw 补面、UV 聚焦、选择及平面投影。16 至 23 的原有边界不变。见[成品验证记录](../compatibility/2026-12-27-0.1.18-windows.md)。

## 如何取舍

| 路线 | 数量 | 实际边界 |
|---|---:|---|
| Python 适配 | 14 | 使用现有操作器、BMesh、RNA 或 NumPy。每一项仍需接入 AxisMeld 的上下文、事件、撤销和数据保护。 |
| C++ 原生扩展 | 5 | 08 扩每视图参考状态，11 解除三个专用命令对形态键的限制。13、14、21 仅在覆盖内置 UV 手柄、原生多目标平移或更多直绑槽时做。 |
| 混合 | 2 | 05 和 15 先验证 Python 路径。要求在原生编辑网格连续预览，或跨多种原生命令追踪顶点身份时，再扩 C++。 |
| 对照 | 2 | 缩放手感和游戏导出先核对实际需求。已有行为满足需求时可以结束。 |

**可直接复用的单位是函数。** 9 个文件中的 26 个函数已隔离试算，归在上表对应任务内。没有确认可以把整套操作器连同注册、键位和存储原样搬入的功能。MWK 是 Python 扩展，表中 C++ 需求来自 AxisMeld 对既有原生路径的要求。风险等级描述误写工程、破坏交互或跨模块返工的可能影响，不是工期估算。

[AxisMeld 0.1.12](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-0.1.12-preview) 基于 Blender 5.4 Alpha，程序源码为 `4767ab01ede`。本次核对的开发树为 `axismeld/phase-2a` 的 `3cbcb5774df`。[MWK 0.34.0](https://github.com/5hyuns/maya-workflow-kit-for-blender/releases/tag/v0.34.0) 固定提交 `45ed7f260d2`。[扩展清单](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/blender_manifest.toml#L15) 排除 Blender 5.4，支持 5.2 LTS 与 5.3。不要通过改版本上限整包启用。旧的 [0.22 调研](2026-11-24-mwk-maya-migration-audit.md)只用于追溯早期手势观察。

## 建议顺序

1. **先测交互。** 01 的中途松键、02 的不同鼠标回报率、03 的旧配置往返可以独立交付。04 用同一个封闭样件验证开槽和穿孔。原命令始终可用。
2. **建模与重拓扑并行。** 04 → 05。06 与 07 独立。08 → 09，完成分件高模上的 Quad Draw 后再决定是否做 14。
3. **数据保护按需提前。** 10 与静态原型并行。任何操作准备支持带变形或动画的数据时，先执行 10。之后 11、12、15 各自验证，建模历史不依赖完整的形态键算法。
4. **专业模块单独推进。** 16 → 17，17 同时依赖 10。18、19、20 独立。按[模块归属](2026-12-15-team-modules.md)分工，不恢复已退役的雕刻和外部发送入口。

## 已隔离验证的函数

用发行包内的 Python 3.13.13 和 NumPy 2.3.4，从 MWK 官方 ZIP 静态提取审阅过的函数定义，只提供所需常量、数学和标准库依赖。没有导入插件、注册操作器或读写用户场景。跟踪到 26 个函数均被调用，24 组断言通过。计数按断言组，包含通过调用链间接执行的辅助函数。

| 对应任务 | MWK 源文件与函数 | 断言组 | 输入与结果 |
|---|---|---:|---|
| 01 | [uv_manip_drag.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_manip_drag.py#L189) · `round_to` | 1 | 步长 1 时 2.5 → 2，−1.5 → −2。步长 0 保留原值。核对半格舍入规则。 |
| 02 | [uv_brush_math.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_brush_math.py#L19) · `falloff`、`sculpt_falloff`、`distances`、`sculpt_weights`、`grab`、`pinch`、`spaced_points` | 7 | 半径 2 的中心、半径中点和边缘权重为 1、0.5、0。另测零半径、固定点、收缩、90° 扭转。长度 10、步长 3 分一次和 4＋6 两次，结果与余距 1 一致。 |
| 06 | [bevel_width.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/bevel_width.py#L372) · `profile` | 1 | 深度 −2、−1、0、1、2 检查端点钳制与曲线换算，0 对应 0.25，1 对应 0.5。未测拓扑。 |
| 16 | [skin_bind.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_bind.py#L53) · `closest_distance_weights`、`hierarchy_candidates` | 2 | 两条竖直骨段横向间距 2。中点权重各半，启用层级且上限 1 时等距选首项，骨段上的点归该骨段。 |
| 17 | [skin_layers_math.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_layers_math.py#L17) · `clamp_rows`、`coverage`、`composite`、`normalize_rows`、`mirror_columns`、`smooth` | 3 | 双层叠加 25% 后得到 0.75 与 0.25。另测遮罩、空行、镜像换列和局部平滑。锁组由宿主保护。 |
| 19 | [time_range.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/time_range.py#L16) · `zone`、`new_range`、`map_frame` | 3 | 0 至 10 拉伸到 20 时第 5 帧到第 10 帧，比例为 2。短区间判移动，端点不得反穿。 |
| 20 | [anim_layer_keys.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/anim_layer_keys.py#L59) · `compose`、`solve` | 3 | 初始 2，目标 5，下层加法权重 0.5，上层以 0.25 覆盖为 8，反算下层值为 4，正算回 5。全覆盖保留旧值。 |
| 22 | [manip_scale.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/manip_scale.py#L68) · `uniform_factor`、`axis_factor` | 2 | 中心横移 15 像素、每像素 0.1、半径 3 得 1.5。单轴拖动 −10、基长 20 得 0.5。仅作对照。 |
| 23 | [game_exporter.py](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/game_exporter.py#L345) · `unique_name`、`clip_files` | 2 | take09 与 take10 已存在时得到 take11。逐片段输出只检查启用项的计划文件名，不访问输出文件。 |

**还值得拆取但未试跑的部分。** [智能挤出的三角形裁剪](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_geometry.py#L47)依赖向量与每层 UV 插值。[倒角限宽](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/bevel_width.py#L300)依赖实际 BMesh 邻接。[Quad Draw 平均位移](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/quad_draw_soft.py#L86)依赖 mathutils 与逐点投射。三者都需要真实几何样件，不能从数值试算推断结果。

### 复用时保留来源

- 参考包 `maya-workflow-kit-0.34.0.zip` 的本次 SHA-256 为 `a18ffe627fe5a4bc8c5aaded699f2e5b87bee8b95a9525809e6b85fac4e19f88`。固定源文件、提交、原始摘要、作者、原许可、修改内容和日期，区分直接摘取、派生和独立实现。
- 依照[项目已有的 Quad Draw 复用方式](2026-12-20-quaddraw.md)，直接摘取或修改的 MWK 代码单独保留原有版权与 `GPL-3.0-or-later` 标识，随交付提供对应源码和[许可正文](../../release/license/spdx/GPL-3.0-or-later.txt)。不要替换为项目自有文件头。资源另查 [ASSETS_LICENSE.txt](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/ASSETS_LICENSE.txt)。本清单没有引入第三方运行时代码。
- 不引入整套 allset 注册、全局按键轮询、工作区替换和持久属性。保留英文稳定 ID、双语显示、快捷键覆盖、正文与 Options 独立校验。命令注册、工具架、热盒沿用[现行指南](2026-12-20-workflow-guide.md)，不直接编辑生成的菜单快照。

## P0　先补高频操作和可取消的智能挤出

- [x] [MWK-01 UV 拖动中切换 X、V、J](#mwk-01) · Python · 中风险
- [x] [MWK-02 UV 画笔等距补笔与固定抓取](#mwk-02) · Python · 中风险
- [x] [MWK-03 标记菜单模板、换位与冲突提示](#mwk-03) · Python · 低风险
- [x] [MWK-04 智能挤出先打通开槽、穿孔与取消](#mwk-04) · Python · 高风险

<a id="mwk-01"></a>

### MWK-01　UV 拖动中切换 X、V、J

现有精确变换在起拖时读取 J，拖动中将 J 透传。先让已有移动预览能随按下或松开 X 网格、V 点、J 步进即时重算，再扩展到旋转和缩放的步进。

沿用 UV 精确变换的源视图、初始坐标与软选权重。每次从起点重算，按键释放恢复上一个有效临时模式，再恢复用户原设置。区分物理 V 键与 V 轴手柄。未接管的原生操作留给 13。

**验收**　拖到一半按 X、V，先松 V 再松 X。静止时也更新。测非方形图、负 UV、跨 UDIM、同位不同壳和自定义键。Esc 与失焦零写入，提交一次撤销。

MWK · [uv_manip_drag.py L189](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_manip_drag.py#L189) · [uv_manip_drag.py L666](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_manip_drag.py#L666)

AxisMeld · [precision.py L77](../../scripts/modules/axismeld/uv_editor/precision.py#L77) · [precision.py L174](../../scripts/modules/axismeld/uv_editor/precision.py#L174) · [shortcuts.py L140](../../scripts/modules/axismeld/uv_editor/shortcuts.py#L140)

<a id="mwk-02"></a>

### MWK-02　UV 画笔等距补笔与固定抓取

现有笔刷每个鼠标事件各自分段，单次最多 64 段。MWK 允许跨事件累计余距，Grab 还能使用按下时的权重。先做采样一致性，再按需增加扭转、向内收缩和反向推开。

衔接现有可编辑 UV 点、相邻关系和笔画预览。把上次不足一个步长的余距带到下一事件，零位移跳过，单次预算耗尽则保留剩余线段。固定点、隐藏面及当前壳限制先于权重。

**验收**　同一直线路径分 1、2、100 个事件，采样位置和末尾余距一致。测暂停、急转、长距离跳变、固定点、不同 UV 集和取消。比较稀疏与密集输入时的最终坐标。

MWK · [uv_brush_math.py L197](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_brush_math.py#L197) · [uv_brush_math.py L403](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_brush_math.py#L403)

AxisMeld · [brush.py L249](../../scripts/modules/axismeld/uv_editor/brush.py#L249) · [stroke_model.py L9](../../scripts/modules/axismeld/uv_editor/stroke_model.py#L9)

<a id="mwk-03"></a>

### MWK-03　标记菜单模板、换位与冲突提示

AxisMeld 已有四组个人菜单及绑定查询。补上复制现有布局、按名称保存模板、同层换位、绑定前提示冲突。优先服务经常切换工具组合的用户。

模板只存稳定命令 ID、方向、顺序和显示名。套用到现有四个槽，使用原校验器。不可执行脚本，不按翻译后的文字找命令。切换模板不改用户键位。

**验收**　旧配置往返一致。中英文重启、两行互换、快捷键冲突、重复方向、未知命令、环形引用及超界树均有确定行为。取消导入不改原配置。

MWK · [user_menus.py L594](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/marking/user_menus.py#L594) · [user_menus.py L636](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/marking/user_menus.py#L636) · [menu_editor.py L359](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/marking/menu_editor.py#L359)

AxisMeld · [marking_profile.py L6](../../scripts/modules/axismeld/marking_profile.py#L6) · [marking_editor.py L226](../../scripts/modules/axismeld/marking_editor.py#L226) · [hotkey_keyboard.py L604](../../scripts/modules/axismeld/hotkey_keyboard.py#L604)

<a id="mwk-04"></a>

### MWK-04　智能挤出先打通开槽、穿孔与取消

当前 Smart Extrude 指向流形挤出，取消平移可能保留拓扑。MWK 对封闭网格的扫掠体做精确并差。先用独立命令实现沿法线拉出、内切、贯穿，不覆盖旧命令。

从一次不可变输入建立临时工作网格，生成扫掠体并调用 Blender 精确布尔。仅处理单对象内的闭合一致流形，先拒绝形态键、不可逆变换和不能安全保留的数据。只在确认时提交，失败和取消释放所有临时数据。

**验收**　用带材料、两套 UV 的封闭板测凹槽、穿孔、同物体两壳、相邻独立对象和整件被减空。失败留在上次有效预览并明确提示，Esc 恢复原拓扑、选择和轴心，确认只占一步撤销。

MWK · [smart_geometry.py L31](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_geometry.py#L31) · [smart_geometry.py L157](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_geometry.py#L157) · [smart_extrude.py L94](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_extrude.py#L94)

AxisMeld · [modeling_mesh.py L446](../../scripts/modules/axismeld/modeling_mesh.py#L446) · [context_modeling_hotbox.py L198](../../scripts/modules/axismeld/context_modeling_hotbox.py#L198) · [mesh_ops.cc L302](../../source/blender/editors/mesh/mesh_ops.cc#L302)

## P1　完善硬表面建模与分件重拓扑

- [x] [MWK-05 智能挤出连续调参和组合手柄](#mwk-05) · 混合 · 高风险 · 依赖 04
- [x] [MWK-06 倒角按硬边或夹角筛选并限制宽度](#mwk-06) · Python · 中风险
- [x] [MWK-07 Quad Draw 软选拖动](#mwk-07) · Python · 中风险
- [x] [MWK-08 Make Live 多参考列表与视图历史](#mwk-08) · C++ · 高风险
- [x] [MWK-09 Quad Draw 多目标命中与遮挡](#mwk-09) · Python · 高风险 · 依赖 08

<a id="mwk-05"></a>

### MWK-05　智能挤出连续调参和组合手柄

0.1.15 使用[组合手柄](2026-12-27-015-gizmo.md)，沿用 0.1.13 每次从同一份输入重建预览的会话。上一次已确认的布尔结果不做跨会话追溯。

MWK 在同一次挤出上继续移动、旋转、缩放顶盖。它的 Smart Extrude 只记住会话内最近一次匹配操作。

先复用 Python 参数、顶盖身份和视图内编辑。旋转跨原始面时按法向位移正负拆扫掠体，同步插值 UV。若要求在原生编辑网格内完成预览并避免临时场景物体，接入已有 C++ 事务与 geometry::boolean::mesh_boolean，优先评估 MeshArr。不要另写布尔内核。

**验收**　连续三次调参不重复挤出。测跨正负面旋转、凹区、非均匀缩放、极小厚度和无求解器。切目标后不可误改旧结果。测每次拖动的耗时分布、撤销和临时对象残留。

MWK · [smart_geometry.py L51](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_geometry.py#L51) · [smart_extrude.py L181](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_extrude.py#L181) · [smart_extrude.py L1](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/ui/smart_extrude.py#L1)

AxisMeld · [editmesh_axismeld_extrude.cc L300](../../source/blender/editors/mesh/editmesh_axismeld_extrude.cc#L300) · [GEO_mesh_boolean.hh L100](../../source/blender/geometry/GEO_mesh_boolean.hh#L100) · [editmesh_intersect.cc L338](../../source/blender/editors/mesh/editmesh_intersect.cc#L338)

<a id="mwk-06"></a>

### MWK-06　倒角按硬边或夹角筛选并限制宽度

沿用现有倒角和中键调参，增加选边、硬边、夹角三种候选，以及基于邻边的宽度上限。MWK 将 Smart Bevel 标为 Maya 2027 特性，在本项目放到可选扩展。

直接试用 profile 深度换算，筛选和滑移限宽按 BMesh 适配，复用 mesh.bevel。仅允许目标域可见双面边。非均匀缩放按实际边向求世界宽度。MWK 的两种焊距取最大值、未实现的沿面切割与孤弧清除均不照搬。

**验收**　短边密集、开边、隐藏、负尺度、非均匀尺度分别测试。验证上限前后无退化、普通倒角结果不变，参数显示实际生效宽度。仅在需要改原生模态重算时扩 C++。

MWK · [smart_bevel.py L84](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_bevel.py#L84) · [smart_bevel.py L147](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/smart_bevel.py#L147) · [bevel_width.py L300](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/bevel_width.py#L300)

AxisMeld · [modeling_mesh.py L459](../../scripts/modules/axismeld/modeling_mesh.py#L459) · [editmesh_bevel.cc L291](../../source/blender/editors/mesh/editmesh_bevel.cc#L291) · [editmesh_axismeld_face_bevel.cc L108](../../source/blender/editors/mesh/editmesh_axismeld_face_bevel.cc#L108)

<a id="mwk-07"></a>

### MWK-07　Quad Draw 软选拖动

当前微调围绕拾取组。增加由拾取组平均位移驱动邻域、按权重衰减并重新贴回参考面的行为。

复用已有软选半径和衰减，冻结按下时的选点与权重，镜像点只处理一次。先限定单参考。保留软选时禁自动焊接和预览、提交共享同一结果的约定。

**验收**　测点、边、面、对称中线、薄壳正反面。零权重点不变，无可投射结果时整组拒绝。软选关闭后复现旧行为。

MWK · [quad_draw_soft.py L13](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/quad_draw_soft.py#L13) · [quad_draw_soft.py L86](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/quad_draw_soft.py#L86)

AxisMeld · [quad_tweak.py L88](../../scripts/modules/axismeld/quad_tweak.py#L88) · [quad_settings.py L24](../../scripts/modules/axismeld/quad_settings.py#L24) · [quad_stroke.py L148](../../scripts/modules/axismeld/quad_stroke.py#L148)

<a id="mwk-08"></a>

### MWK-08　Make Live 多参考列表与视图历史

MWK 可登记多个参考对象和最近列表。AxisMeld 现有 ViewCache 只登记一对物体与网格身份，有八个历史位置。要让原生窗口和 RNA 共享列表，需要扩原生状态。

视图内保存有序的物体、网格会话身份及用途。新增只读集合查询和明确增删操作，保留旧单目标接口。多目标首版只供 Quad Draw 使用，禁止隐式把某一项当成移动或创建的参考。避免全局锁定物体。

**验收**　两个视图各登记不同列表。测重名、新建同名、修改器、共享网格、隐藏、删除、撤销和旧单目标。仅供绘制的对象不能流入移动、创建。

MWK · [live.py L19](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/live.py#L19) · [live.py L124](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/live.py#L124)

AxisMeld · [view3d_axismeld_views.cc L484](../../source/blender/editors/space_view3d/view3d_axismeld_views.cc#L484) · [view3d_axismeld_views.cc L2784](../../source/blender/editors/space_view3d/view3d_axismeld_views.cc#L2784) · [rna_space.cc L1395](../../source/blender/makesrna/intern/rna_space.cc#L1395) · [quad_settings.py L30](../../scripts/modules/axismeld/quad_settings.py#L30)

<a id="mwk-09"></a>

### MWK-09　Quad Draw 多目标命中与遮挡

跨多个零件放点时，按世界空间命中深度选择前表面。处理非均匀缩放和剪切，避免用不同局部空间的距离相互比较。

每次事件解析已求值目标和可见性，等比变换可走局部查询，非等比最近点按世界空间求。保留 AxisMeld 的首遮挡规则，背向首面被拒绝也不能自动穿到后面。拖动中目标集合变化则取消。

**验收**　交叠同深度、前遮挡、背面、转换尺度、镜像、偏移后再投射。单参考结果与旧版一致，目标顺序有确定的平手规则。对 1、8、32 个目标计时后决定是否下沉查询。

MWK · [live.py L288](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/live.py#L288) · [live.py L315](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/live.py#L315) · [quad_draw_surface.py L1](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/quad_draw_surface.py#L1)

AxisMeld · [quad_surface.py L65](../../scripts/modules/axismeld/quad_surface.py#L65) · [quad_surface.py L131](../../scripts/modules/axismeld/quad_surface.py#L131) · [quad_stroke.py L195](../../scripts/modules/axismeld/quad_stroke.py#L195)

## P2　改拓扑后的数据保护、历史与原生交互

- [x] [MWK-10 拓扑编辑前检查与顶点数据追踪](#mwk-10) · C++ 与 Python · 高风险
- [x] [MWK-11 让原生挤出和面边界倒角支持形态键](#mwk-11) · C++ · 高风险 · 依赖 10
- [x] [MWK-12 挤出到倒角的可编辑建模历史](#mwk-12) · Python · 高风险 · 依赖 10
- [x] [MWK-13 原生 UV 手柄接收拖动中的临时吸附](#mwk-13) · C++ · 中风险 · 依赖 01
- [x] [MWK-14 多目标吸附扩展到原生移动](#mwk-14) · C++ · 高风险 · 依赖 08、09
- [x] [MWK-15 顶点动画曲线随拓扑变化重映射](#mwk-15) · 受控删点 · 高风险 · 依赖 10

<a id="mwk-10"></a>

### MWK-10　拓扑编辑前检查与顶点数据追踪

0.1.15 的[原生检查和点来源](../../source/blender/editors/mesh/editmesh_axismeld_topology.cc)与编辑命令共用。面挤出、点挤出和面边界倒角拥有可靠的复制或切边路径，来源不全时拒绝提交。动画保护限于当前物体、网格及形态数据的索引动画。

MWK 会在拓扑变化后处理权重、形态键及逐顶点动画。先为新工具建立可验证的来源记录，避免按顶点序号或空间最近点猜测。

沿用组件追踪。每个输出点记录旧点身份、来源权重和操作类型，面角 UV 独立处理。第一版只报告可保留、需拒绝和原因。旧点无法证明对应时保留原数据并停止提交。

**验收**　准备同点数重排、同位异壳、近距离薄板、非活动 UV、锁定权重和带关键帧网格。刻意破坏一个来源，验证原件和旧动画不变。

MWK · [point_data.py L19](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/point_data.py#L19) · [point_key_guard.py L2](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/point_key_guard.py#L2) · [model_history.py L540](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/model_history.py#L540)

AxisMeld · [component_tracking.py L89](../../scripts/modules/axismeld/component_tracking.py#L89) · [component_tracking.py L329](../../scripts/modules/axismeld/component_tracking.py#L329) · [component_snapshot.py L1](../../scripts/modules/axismeld/component_snapshot.py#L1)

<a id="mwk-11"></a>

### MWK-11　让原生挤出和面边界倒角支持形态键

0.1.15 按[相对形态契约](2026-12-27-015-relative-checks.md)验证三条命令。带骨架的挤出选项见[单骨架样例](2026-12-27-015-rig.md)。绝对键、锁定形态和智能布尔继续保护。

0.1.14 及以前的三条专用原生命令显式拒绝带形态键的网格。要在原命令内放开限制，必须修改 C++ 校验和提交过程。

先改一条面挤出。复用 BMesh 数据层插值，明确 Basis、相对形态、活动形态与锁组规则，验证所有层数和输出点对应后一次提交。再扩点挤出、面边界倒角。不能只删除 !mesh->key。

**验收**　测 Basis 加两个相对形态、非 Basis 活动项、骨架权重与锁组。逐形态和混合值比较未编辑区域及新点形变，撤销、重做、重开一致。未经验证的绝对形态继续拒绝。

MWK · [point_data.py L70](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/point_data.py#L70) · [extrude_edge_vertex.py L143](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/extrude_edge_vertex.py#L143)

AxisMeld · [editmesh_axismeld_extrude.cc L57](../../source/blender/editors/mesh/editmesh_axismeld_extrude.cc#L57) · [editmesh_axismeld_vertex_extrude.cc L55](../../source/blender/editors/mesh/editmesh_axismeld_vertex_extrude.cc#L55) · [editmesh_axismeld_face_bevel.cc L80](../../source/blender/editors/mesh/editmesh_axismeld_face_bevel.cc#L80) · [bmesh_interp.cc L693](../../source/blender/bmesh/intern/bmesh_interp.cc#L693)

<a id="mwk-12"></a>

### MWK-12　挤出到倒角的可编辑建模历史

现有历史入口能浏览修改器关系，不能由此推断任意网格编辑都可重放。MWK 的持久历史默认关闭，使用初始输入和版本化配方。

先限定静态独占网格，支持普通挤出、普通倒角两个节点。先做会话内修改前级，再做显式开启的跨文件保存。每次在工作副本回放，核验引用和拓扑后整体替换。重开只解析白名单数据，拒绝超限或未知版本，不自动运行脚本。

**验收**　修改挤出高度后倒角仍在正确边。改段数、同点数重排或断引用时可拒绝并保留最后结果。测单步撤销、文件增量、重开、复制隔离、清除历史及无残留。智能挤出另算。

MWK · [model_history.py L252](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/model_history.py#L252) · [model_history.py L386](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/model_history.py#L386) · [history_references.py L126](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/history_references.py#L126) · [preferences.py L817](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/preferences.py#L817)

AxisMeld · [context_history.py L1](../../scripts/modules/axismeld/context_history.py#L1) · [component_tracking.py L329](../../scripts/modules/axismeld/component_tracking.py#L329) · [channel_actions.py L1](../../scripts/modules/axismeld/channel_actions.py#L1)

<a id="mwk-13"></a>

### MWK-13　原生 UV 手柄接收拖动中的临时吸附

若目标覆盖直接从 Blender 内置 UV 手柄启动的变换，仅扩 Python 精确工具不够。

先回放确认哪些入口确实绕过 01。只为缺失的 UV 变换接入 TransInfo 状态与原生事件分发。保留 3D X/C/V/J 行为、用户改键和数字输入优先级。已有路径覆盖时不开发。

**验收**　同一 UV 选区分别从工具、轴手柄、中键启动，比较最终坐标。测试中途离开区域、松键次序和取消后还原，Blender 兼容布局不受影响。

MWK · [uv_manip_drag.py L494](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_manip_drag.py#L494) · [uv_manip_drag.py L787](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/uv_manip_drag.py#L787)

AxisMeld · [transform_gizmo_2d.cc L1](../../source/blender/editors/transform/transform_gizmo_2d.cc#L1) · [transform_axismeld_snap.cc L383](../../source/blender/editors/transform/transform_axismeld_snap.cc#L383) · [transform_axismeld_snap.cc L534](../../source/blender/editors/transform/transform_axismeld_snap.cc#L534)

<a id="mwk-14"></a>

### MWK-14　多目标吸附扩展到原生移动

0.1.17 在 Make Live 登记 2 至 32 个独立静态网格，支持物体与网格编辑模式的中心和平面移动。[移动场景和边界](2026-12-27-017-live-checks.md)。仅绘制多目标不依赖本项。

在原生变换里只接受明确有移动资格的参考集合。沿用单轴自由移动及临时吸附优先。先支持中心和平面手柄，创建工具单独保留旧路径，禁止把绘制专用目标自动提升为全局目标。

**验收**　对象和编辑模式分别测中心、单轴、平面、遮挡、拖离参考、按住 V 再松开、取消和撤销。不得吸到列表外表面，不能移动参考自身。

MWK · [live_translate.py L1](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/live_translate.py#L1) · [live.py L288](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/live.py#L288)

AxisMeld · [transform_axismeld_snap.cc L369](../../source/blender/editors/transform/transform_axismeld_snap.cc#L369) · [transform_axismeld_soft_targets.cc L120](../../source/blender/editors/transform/transform_axismeld_soft_targets.cc#L120) · [view3d_placement.cc L1280](../../source/blender/editors/space_view3d/view3d_placement.cc#L1280)

<a id="mwk-15"></a>

### MWK-15　顶点动画曲线随拓扑变化重映射

0.1.17 仅支持[受控删除未动画顶点](2026-12-27-017-point-motion.md)。通用原生删除、合并、分离与复制没有自动重映射。顶点位置关键帧与顶点颜色动画是不同数据。删除、合并、复制后，动画曲线可能仍指向旧索引。

先在单一受控操作上用 Python 追踪顶点和 F-Curve 路径，明确新点继承及冲突规则。若要覆盖原生编辑器命令，需在拓扑提交处提供真实来源。只在能证明对应的路径支持。

**验收**　两个同位点带不同动画，删除前一个点后核对整段帧值和切线。检查分离、合并、共享 Action、驱动与子帧。未定义冲突拒绝，不按序号直接继承。

MWK · [point_key_motion.py L81](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/point_key_motion.py#L81) · [point_key_motion.py L142](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/point_key_motion.py#L142) · [point_key_guard.py L2](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/point_key_guard.py#L2)

AxisMeld · [component_tracking.py L329](../../scripts/modules/axismeld/component_tracking.py#L329) · [vertex_keys.py L1](../../scripts/modules/axismeld/vertex_keys.py#L1) · [bmesh_mesh_convert.cc L1](../../source/blender/bmesh/intern/bmesh_mesh_convert.cc#L1)

## P3　绑定与动画专项

- [ ] [MWK-16 最近距离绑定与影响骨骼预览](#mwk-16) · Python · 中风险
- [ ] [MWK-17 蒙皮图层合成、镜像与平滑](#mwk-17) · Python · 高风险 · 依赖 10、16
- [ ] [MWK-18 关节创建对称与常用约束](#mwk-18) · Python · 中风险
- [ ] [MWK-19 时间轴选段平移与缩放关键帧](#mwk-19) · Python · 中风险
- [ ] [MWK-20 动画层按通道反算打键](#mwk-20) · Python · 高风险

<a id="mwk-16"></a>

### MWK-16　最近距离绑定与影响骨骼预览

MWK 能按最近关节距离或层级筛选影响。AxisMeld 已有骨架、自动权重和包络绑定，先补不同的权重求解方式。

按世界单位生成关节线段，NumPy 分块求解，限制最大影响数。先只展示结果与修改范围，显式确认后写入。保留锁组、原有非变形组和已有绘制权重，拒绝共享数据及来源不明的多骨架。

**验收**　测重合骨骼、零长末端、左右等距、非单位尺度、影响上限和锁组预算。可归一化行的权重和接近 1，无候选时提示。撤销恢复原组名与权重。

MWK · [skin_bind.py L53](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_bind.py#L53) · [skin_bind.py L82](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_bind.py#L82) · [skin_influences.py L64](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_influences.py#L64)

AxisMeld · [space_axismeld_native_rigging.py L107](../../scripts/startup/bl_ui/space_axismeld_native_rigging.py#L107) · [skin_weight_ops.py L10](../../scripts/modules/axismeld/skin_weight_ops.py#L10) · [skin_weight_plan.py L1](../../scripts/modules/axismeld/skin_weight_plan.py#L1)

<a id="mwk-17"></a>

### MWK-17　蒙皮图层合成、镜像与平滑

将图层遮罩、透明度、镜像与局部平滑分开实现。AxisMeld 已有归一化和小权重清理，不重复开发。

直接复用数组计算。先支持两层预览与显式烘焙，拓扑签名包含顺序和连接，镜像要验证行列配对。避免逐点逐组全量重写。实测写回为瓶颈再扩 C++ 批量接口。

**验收**　透明度 0、1、局部遮罩和空层。验证镜像两次、锁组、隐藏点、同点数重排拒绝及存盘重开。测峰值内存和每笔提交成本。

MWK · [skin_layers_math.py L30](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_layers_math.py#L30) · [skin_layers_math.py L105](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_layers_math.py#L105) · [skin_layers.py L159](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/skin_layers.py#L159)

AxisMeld · [skin_weight_ops.py L100](../../scripts/modules/axismeld/skin_weight_ops.py#L100) · [AXM_skin_weights.hh L32](../../source/blender/axismeld/AXM_skin_weights.hh#L32) · [rna_object_api.cc L91](../../source/blender/makesrna/intern/rna_object_api.cc#L91)

<a id="mwk-18"></a>

### MWK-18　关节创建对称与常用约束

从用户实际操作链补关节对称、创建 IK、父级与朝向约束，优先于补齐全部关节标签。

映射原生 Armature 编辑、IK、Copy Rotation 或 Child Of。保持偏移、骨骼轴与空间约定要逐项核对。对称平面上只建一次，已有同名骨骼不靠名字配对。

**验收**　测试根关节、已有父关节、镜像链、非零骨骼滚转、保持偏移和循环约束拒绝。取消与撤销同步处理两侧，保留原生绑定入口。

MWK · [joint_tool.py L1](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/joint_tool.py#L1) · [ik_handle.py L1](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/ik_handle.py#L1) · [menu_map.py L471](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/ui/menu_map.py#L471) · [menu_map.py L499](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/ui/menu_map.py#L499)

AxisMeld · [rigging_workspace_catalog.py L11](../../scripts/modules/axismeld/rigging_workspace_catalog.py#L11) · [rigging.py L1](../../scripts/modules/axismeld/workflows/rigging.py#L1) · [space_axismeld_native_rigging.py L1](../../scripts/startup/bl_ui/space_axismeld_native_rigging.py#L1)

<a id="mwk-19"></a>

### MWK-19　时间轴选段平移与缩放关键帧

区分现有播放预览范围与真正移动关键帧的编辑操作。MWK 从拖动起点快照计算整段移动和端点缩放。

先在独立入口预览旧帧和新帧，检测碰撞后拒绝或显式选择策略。原函数对缩放结果取整，子帧走保精度分支，不直接用 clashes() 删除重叠键。

**验收**　测单帧、负帧、端点交叉、子帧、非线性切线和同帧冲突。取消恢复时刻、插值与手柄，旧 Shift 拖选仍可用。

MWK · [time_range.py L16](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/time_range.py#L16) · [time_range.py L49](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/time_range.py#L49)

AxisMeld · [space_time.py L77](../../scripts/startup/bl_ui/space_time.py#L77) · [space_time.py L686](../../scripts/startup/bl_ui/space_time.py#L686) · [axismeld_time_slider_events.py L1](../../tests/python/axismeld_time_slider_events.py#L1)

<a id="mwk-20"></a>

### MWK-20　动画层按通道反算打键

现有 NLA 工具可作为入口。先实现单物体标量通道在指定层打键后得到目标视觉值，之后再考虑骨骼与多成员。

复用 compose、solve 的标量部分，使用现有 Action 槽与 NLA 求值复核。上层完全覆盖、零权重、负缩放、四元数和不受支持的混合模式须明确处理。禁止自动搬移既有 Action。

**验收**　测叠加、覆盖、正比例缩放、全覆盖、同 Action 多槽和子帧。重新求值不匹配时不写键。旧 NLA 顺序和静音状态不变。

MWK · [anim_layer_keys.py L59](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/anim_layer_keys.py#L59) · [anim_layer_keys.py L95](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/anim_layer_keys.py#L95) · [anim_layer_tracks.py L135](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/anim_layer_tracks.py#L135)

AxisMeld · [space_axismeld_dock.py L2327](../../scripts/startup/bl_ui/space_axismeld_dock.py#L2327) · [animation.py L1](../../scripts/modules/axismeld/workflows/animation.py#L1) · [channel_actions.py L1](../../scripts/modules/axismeld/channel_actions.py#L1)

## 按需评估　只有确认需求或差距后再开工

- [ ] [MWK-21 个人菜单第五个直绑槽与更深子环](#mwk-21) · C++ · 中风险 · 依赖 03
- [ ] [MWK-22 3D 缩放手感与手柄记忆对照](#mwk-22) · 对照 · 中风险
- [ ] [MWK-23 游戏导出预设与动画片段文件规划](#mwk-23) · 对照 · 中风险

<a id="mwk-21"></a>

### MWK-21　个人菜单第五个直绑槽与更深子环

只有需要同时直绑超过四个根，或突破现有子路径深度时才做。任意数量的离线模板无需扩槽。

同步修改 Python 配置校验、C++ 根识别与路径解析、快捷键注册和版本迁移。保留完整 ID、深度限制和路径预算。不得直接把 MWK 的任意配置载入运行时。

**验收**　旧四槽配置无损，新增槽可重绑，异常深度、循环和未知 ID 拒绝。回放边缘、回中、父子返回和持键多次唤起。

MWK · [user_menus.py L594](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/marking/user_menus.py#L594) · [menu_editor.py L359](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/marking/menu_editor.py#L359)

AxisMeld · [marking_profile.py L6](../../scripts/modules/axismeld/marking_profile.py#L6) · [AXM_hotbox_menu.hh L18](../../source/blender/axismeld/AXM_hotbox_menu.hh#L18) · [marking_editor.py L226](../../scripts/modules/axismeld/marking_editor.py#L226)

<a id="mwk-22"></a>

### MWK-22　3D 缩放手感与手柄记忆对照

AxisMeld 已有原生手柄记录、临时吸附和 Shift 操作。MWK 的中心横向缩放与单轴比例公式只作参照，尚无同输入比较证明更好。

录制 Maya 2026、AxisMeld、MWK 的相同屏幕位移和比例，比较正交、透视、远近、轴向与偏心。仅当确认差距且需修改原生模态时接入原生 resize 输入。

**验收**　记录比例、活动轴、再次选择及中键复用结果。保留负缩放保护、数字输入与用户键图。零半径、零投影轴长必须回退。若无差异，关闭本项。

MWK · [manip_scale.py L68](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/manip_scale.py#L68) · [manip_scale.py L93](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/manip_scale.py#L93)

AxisMeld · [transform_mode_resize.cc L275](../../source/blender/editors/transform/transform_mode_resize.cc#L275) · [transform_gizmo_3d.cc L449](../../source/blender/editors/transform/transform_gizmo_3d.cc#L449) · [transform_ops.cc L2208](../../source/blender/editors/transform/transform_ops.cc#L2208)

<a id="mwk-23"></a>

### MWK-23　游戏导出预设与动画片段文件规划

MWK 有独立游戏导出窗口、模型与片段预设。AxisMeld 根据既有决定已隐藏未实现的 Game Exporter，不自动恢复旧入口。

可先做纯内存的片段命名、输出清单与冲突提示，复用现有 FBX 流程。禁止直接将场景提供的名称当作路径。多 Take 合并、改轴、归原点与骨架重写另行验证。

**验收**　仅做方案验证。重名、中文、空名、目录外路径、大小写冲突、取消均不写文件。实际启用前须在独立副本回读帧段和根变换，场景帧范围、选择及原件保持不变。

MWK · [game_exporter.py L345](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/game_exporter.py#L345) · [game_exporter.py L539](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/45ed7f260d2327faec55447eb295a8920c0aa3fc/src/allset/operators/game_exporter.py#L539)

AxisMeld · [file_workflows.py L49](../../scripts/modules/axismeld/file_workflows.py#L49) · [export_selection.py L33](../../scripts/modules/axismeld/export_selection.py#L33) · [axismeld_export_selection.py L1](../../tests/python/axismeld_export_selection.py#L1)

## 保持不变与回归范围

- **保存规则。** 按[已确认的 UV 合并约定](2026-12-18-uv-integration.md)，Maya 布局保存会移除本地可写且有 UV 的网格接缝标记，含共享和隐藏网格。Blender 兼容界面保留。用临时副本独立重开，检查两套 UV 坐标不变，区分保存副本后的内存恢复与磁盘文件。此处不改默认行为。
- **几何与历史。** 验收提交、失败、取消、撤销、重做和关闭重开。拒绝清空未知数据层或用数量、名称、最近点代替身份。04 限定静态网格，不能将 [MWK 的权重修复](https://github.com/5hyuns/maya-workflow-kit-for-blender/releases/tag/v0.34.0)推及[明确拒绝形态键的 Smart Extrude](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/v0.34.0/docs/smart_extrude.md)。
- **输入与预览。** 主菜单、热盒、工具架优先复用同一操作器。核对两视图、切换工具、失焦、自定义键、Blender 兼容界面。用同一视图与网格分别记录首次、重复中位、P95、撤销耗时和峰值内存。没有同条件证据前不声称新实现更快。
- **不整包替换。** 不用 MWK 的自绘大纲替代现有对象层级与 Common，不接管 3D 全局键表，不把 Python 执行器放进现有菜单搜索框。保留[热盒命中与布局约定](2026-09-14-hotbox-reference-contract.md)、[单目标和仅绘制参考边界](2026-12-20-quadreference.md)及[既有文件入口范围](2026-12-23-017-feedback.md)。菜单名称相同不代表交互或算法等价。

## 验证与接手

上次将 quickcheck 的 100 个脚本分开跑，96 个通过。已知四个未通过项与这份规划分开追踪。热盒选择集的 bpy 模拟缺少 props，建模命令表及输入审计提示过期，工作区菜单测试与文件菜单过滤后的清单不一致。修复时分别追查测试替身、真实命令、输入变化及已确认的 #88 过滤规则。不要仅为通过检查刷新快照或恢复已隐藏的菜单。

本次重跑以下 6 组独立检查，69 个用例通过。它们检查的是原有行为，未覆盖新增工具或上述四个失败项。

```powershell
python -B -I -X utf8 tools/axismeld/quickcheck.py --only axismeld_workflows_test axismeld_uv_recovery_test axismeld_time_slider_test axismeld_hotbox_lists_test axismeld_component_snapshot_test axismeld_component_duplicate_test
```

| 工作 | 可扩展的现有测试或设计 |
|---|---|
| 01、02、13 | [UV 操作回放](../../tests/python/axismeld_uv_editor.py#L2175)和[后续笔画与输入场景](../../tests/python/axismeld_uv_editor.py#L3479)。补中途松键、跨事件笔距和触发入口。 |
| 03、21、22 | [标记菜单事件](../../tests/python/axismeld_019_marking_events.py)、[手柄事件](../../tests/python/axismeld_component_gizmo_events.py)。 |
| 04、05、06、10、11、12、15 | [网格操作](../../tests/python/axismeld_mesh_actions.py)、[组件倒角](../../tests/python/axismeld_component_bevel.py)、[组件追踪](../../tests/python/axismeld_component_tracking_test.py)。补双 UV 板、多壳和同点数重排样本。 |
| 07、08、09、14 | 沿用[参考面投射](2026-12-20-quadprojection.md)与[参考登记](2026-12-20-quadliveentry.md)的约束，新增多目标和双视图回放。 |
| 16 至 20、23 | [权重](../../tests/python/axismeld_skin_weight_events.py)、[绑定工作区](../../tests/python/axismeld_rigging_workspace_events.py)、[时间轴](../../tests/python/axismeld_time_slider_events.py)、[导出选择](../../tests/python/axismeld_export_selection.py)。 |

这次未做 MWK 0.34.0 与 AxisMeld 的同工程窗口对照、原生编译、生产工程回写或长测。开发时按[反馈流程](2026-12-25-github-feedback.md)分项验证。任务勾选仅用于开发跟踪。

## 0.1.18 补充调研与建议顺序

以下是设计候选，未计入已交付功能。沿用原清单 23 项的编号与状态。先扩展经验证的命令选项，再做以下工作。不要同时更改用户的键表、工具架文件和选区。

1. **让用户知道哪个动作收到了按键。** 从 [现有冲突检查](../../scripts/modules/axismeld/hotkey_occupancy.py#L64)的键位和活动模态列表出发，参照 [MWK 的快捷键行](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/keymap/hotkey_rows.py)。按 F 时能区分 3D 和 UV 的聚焦，按 X 时能区分工具内的轴约束和按住吸附。先显示已有候选及来源，只对明确有事件分派证据的操作显示“已接收”。不记录文本框输入，不暗改插件绑定。
2. **把常用插件带到 Maya 风格的工具架。** [MWK 的插件页签](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/ui/shelf_addon_tabs.py)可以手动添加，也能选择自动收集，删除后不会自动加回。AxisMeld 优先仅供用户手动固定。保留原生 N 面板、第三方插件和按键设置。沿用[工具架命令检查](../../scripts/modules/axismeld/shelf_config.py#L137)、[来源视图](../../scripts/modules/axismeld/menubar_runtime.py)和[原生页签激活](../../scripts/startup/bl_ui/space_axismeld_dock.py#L79)。只保存已验证的扩展、面板标识和分类，拒绝任意脚本。插件缺失时保留灰项并说明原因。验收覆盖停用、重启、重装、重名分类、两组视窗和旧配置回读。
3. **按点选顺序分配目标。** [MWK 的选择跟踪](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/operators/pick_order.py#L52)在视图层内保留点选顺序。在模拟数据中分别点选 A、B、C 和 B、A、C，最后均激活 C。MWK 的顺序分别为 ABC 和 BAC，AxisMeld 的[对齐输入](../../scripts/modules/axismeld/align_objects_options.py#L13)都为 CAB，活动物体优先，其余按会话标识排序。两个函数用途不同，结果不表示对齐错误。只在沿线排列、按序配对等明确需要顺序的命令中提供可预览的点选记录。没有顺序的框选不能伪装成逐点点击，撤销、切换视图层和重载后不得沿用失效对象。
4. **快速手势留作可选项。** [MWK 默认关闭该选项](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/preferences.py#L715)。观察以下方向差异再决定是否做用户试用。不能推断真人误选率。不能改变已显示按钮的直接命中、空槽、返回中心取消和子菜单起点。

### 两个方向函数的差异

把同一组轨迹交给 MWK 的 [GestureRecognizer](https://github.com/5hyuns/maya-workflow-kit-for-blender/blob/8d324d7f81f6e036e3f95cdf3ced31047fa15ec1/src/allset/marking/gesture_recognition.py) 和 AxisMeld 0.1.18 本机构建中的 [nearest_marking_rect](../../source/blender/axismeld/intern/hotbox_menu.cc#L1708)。八向菜单没有空槽，中心为 (0,0)，中心半宽和半高各 8 像素。显式传入起点，只比较菜单显示前的方向。轨迹持续 160 毫秒，采样间隔 4、8、16 毫秒，分段线性插值。每条轨迹在这三种间隔下各自的终点输出一致。未模拟停留、松手、子菜单或可见按钮。

| 轨迹，单位为像素 | MWK 开启快速手势 | AxisMeld |
| --- | --- | --- |
| 直达右上 (96,64) | 右上 | 右上 |
| 前 96 毫秒向右 96，接着向上 64 | 上 | 右上 |
| 前 96 毫秒向上 64，接着向右 96 | 右 | 右上 |
| 前 96 毫秒向右 120，接着向左回勾 48 | 左 | 右 |
| 前 128 毫秒向右 110，接着向上 28 | 上 | 右 |

先向右再向上与直达右上到达同一终点。根据最后一段移动判断有助于转弯，同时也会把回勾理解成反向选择。保留现有默认方案。

## 0.1.19 进度

已落地[会话参数、原生撤销与按键诊断](2026-12-27-019-integration.md)，并补齐 UV 壳与边界点。仅参考交互设计，没有分发 MWK 插件。连接保持现有条带约束，按距离合并保留 Blender 距离单位，挤出沿用已有组合工具和形态键检查。诊断可定位原生行，不替用户更改冲突绑定。见[成品验证](../compatibility/2026-12-27-0.1.19-windows.md)。

快速方向、历史重建和插件面板仍按原候选项评估。此次不改变既有手势、用户插件或文件交换规则。

## 0.1.20 进度

参考 MWK 同一工程中切换界面和按键的操作方式，在顶栏提供[双向切换](2026-12-28-020-integration.md)。沿用 Blender 用户偏好与工作区，保留同一进程内的场景和撤销。AxisMeld 与原生偏好各自保存。没有引入 MWK 运行时、自动重启或替换用户工程。

[建模](2026-12-28-020-modeling.md)在既有的挤出和倒角记录上补足影响范围预览和输入变化检测。[UV](2026-12-28-020-uv.md)把平面投影计算与写入分开，选项窗口可以先看结果。任意多步建模历史、第三方插件的私有数据迁移和转弯手势不属于本次交付。

见 [0.1.20 成品验证](../compatibility/2026-12-28-0.1.20-windows.md)。开发记录、成品检查与尚未覆盖的范围分列。

## 0.1.21 进度

- 从候选键表推进到按需试按。首选项选定已有键盘组合后，只查看一次真实的按下分派。快捷键照常执行。插件面板支持手动固定到工具架，原有 N 面板和键表不变。没有开启自动收集。
- 连接与按距离合并的选项支持只读预览。UV 补充五项预览、首边方向和可选的正方形边界单位化。原有点击、单步撤销和正式计算入口保留。见 [设计](2026-12-28-021-integration.md) 和 [成品验证](../compatibility/2026-12-28-0.1.21-windows.md)。
- 后续优先研究点选顺序。只针对确实依赖顺序的排列和配对工具，先给出可预览顺序，再考虑提交。框选、重载和撤销不能沿用失效记录。快速划选保持可选，等实体输入反馈后再调阈值。

## 0.1.22 进度

- [顺序追踪与依赖顺序的工具](2026-12-29-022-integration.md)采用 MWK 在同一选集、同一末项下分辨不同点选路径的思路。拾取记录来自 Blender 编辑网格。每个物体单独维护顺序，框选和旧文件的选择历史不会变成新的点选记录。没有增加全局鼠标监听。
- 顶点排列与配对、连接路径及两物体双点和三点对齐先核对顺序。UV 对连续边链采用拓扑顺序，不能用点选先后来推断缝两侧的归属。排列与拉直共用等距和段长比例参数。
- 下一步优先处理真实建模反馈中仍需反复指定起点与配对方向的场景。跨物体的全局点选队列、闭环起点与方向需单独设计。快速划选继续保持可选，不更改现有手势阈值。

见 [0.1.22 成品验证](../compatibility/2026-12-29-0.1.22-windows.md)。实窗模拟输入、原生坐标拾取、工程保存和独立进程重新打开分别记录。

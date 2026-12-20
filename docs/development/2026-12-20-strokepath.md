# R772 笔画控制曲线与路径曲线

## 依据与边界

Maya 2026 scripts/startup/buildDisplayMenu.mel 对 -strokeCurves 与 -strokeControlCurves 调用 paintEffects/listAllStrokeCurves.mel。后者按 stroke.pathCurve 和 stroke.controlCurve 两个输入查真实曲线连接。bindCurvesToStrokes.mel 绑定曲线世界形状。Blender 现有 ink_curves 产生静态采样副本，ink_modifier 采用空物体 Hook，蜡笔编辑折线属于叠加层，均不提供这两种关联。

本仓 MOD_nodes.cc 接受蜡笔，geometry_fields.cc 的 CurvesFieldInput 读取 curves_or_strokes，node_geo_set_position.cc 支持蜡笔绘图，node_geo_curve_sample.cc 按因子采样，node_geo_curves_to_grease_pencil.cc 区分曲线和实例。直接使用这些原生节点，无外部代码。

## 作用范围

1. Generate 的 curve_utilities.set_stroke_control_curves 仅接受一个活动蜡笔和一条独立开放的传统曲线。单层、当前帧唯一开放折线、图层无额外变换。曲线不得有修改器、父级、约束、动画、形态键、材质或外部造型输入，避免反向依赖。确认后新增可移除的 Geometry Nodes 修改器。相对空间 Object Info 提供曲线，Spline Parameter 读取每点在原笔画上的相对弧长，Sample Curve 提供新位置，Set Position 仅写求值位置。原点序、压力、材质和源数据不变。明确提醒后续添加的笔画也受整个修改器影响。无 Maya 笔刷力场模拟或自动替换原绑定。
2. Display 仅识别当前视层蜡笔启用的几何节点修改器中，直达活动组输出的两条链。Control 为以上采样位置连接。Path 为 Object Info 到 Curves to Grease Pencil 再到输出，As Instance 与 Instances as Layers 必须相符。忽略中间组、重路由、不确定条件、动画节点树与普通路径约束。只操作传统曲线，不推断同名对象。
3. 两类均复用 construction_visibility 的分页名单、可见集合路径与 hide_set 回滚。隐藏/显示都需确认，说明已手动隐藏项、其他使用者和选择影响，复核视图、关系与目标身份。仅修改当前视层，不写 hide_viewport 或渲染。菜单轮询不扫描全视层，操作时才读取引用。热盒退出后复核来源再弹窗。

# 按层级根点选

Maya 2026 的 startup/statusLine.mel 中 setHierSelectMode 分别调用 selectMode -root、-leaf 和 -template。[Autodesk selectMode](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/selectMode.html) 将后代命中提升到最顶层，叶和根模式都可忽略对象掩码。AxisMeld 只接层级根，保留可见性和可选性限制。叶模式需要绕过掩码，模板没有等义对象状态，均不接。原有选择父级、选择层级等命令不变。

SpaceView3D.axismeld_pick_root 为每视区 runtime 位 18，默认关闭，不写场景或键图。仅 Maya 工作区对象模式，VIEW3D_OT_select 左键 CLICK。沿用 blender_default.py 的 _template_view3d_select，Shift 沿用 toggle，Ctrl 沿用按中心拾取，Shift+Ctrl 沿用按中心切换。轴 gizmo、框选、导航、枚举、子对象拾取、脚本 EXEC 和其他区域不变。Tweak 或 fallback 工具可在 PRESS 直接选取并拖动，没有后续 CLICK 时不会提升到根。自定义 PRESS 映射同理。

在 ed_object_select_pick 解析 GPU 或中心命中且已处理骨骼与相机轨迹之后，进入模式切换和取消选择之前，沿原始 Object.parent 找顶层对象。仅命中和根在当前 ViewLayer 均 BASE_SELECTABLE 时替换目标。隐藏、局部视图外、禁选、其他模式根、损坏循环均不清原选择，也不选中子项或中间层。空白点击保持原逻辑。

待验三层嵌套与兄弟切换、禁选 Empty 根、局部视图、两视区独立、Shift 和 Ctrl、Tweak 拖动、Q 框选、空白清选、原生布局及关闭回退。未运行或编译。

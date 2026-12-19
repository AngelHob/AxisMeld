# 骨骼编辑及姿态的 Ctrl+Shift+I 反选

Maya 2026 scripts/startup/hotkeySetup.mel 第 85 行的 Ctrl+大写 I 经 namedCommandSetup.mel 第 221、272 行到 defaultRunTimeCommands.mel 第 1690–1697 行的 invertSelection。AxisMeld 的 selection.invert 已覆盖物体、网格、曲线、曲面和晶格。Armature 和 Pose 有 Maya 全选，但反选只有 Industry Compatible 的 Ctrl+I。这里将通用反选意图落到 Blender 可见可选骨骼，保留原 Ctrl+I 和原全选。

沿用 2026-12-20-control-selection 的附加键方式，只随 selection.invert 的键盘配置补未占用项，既不写偏好也不扩大主配置的冲突范围。快捷键反查显示同一个命令。触发时沿用 _free 的主项、插件和合并键图检查，限定 Maya 预设的三维视窗内容区、空闲且首次按下。权重绘制虽然会收到 Pose 键图，仍放行。无新菜单或按钮。

复用 select_bones 的可见性和单骨架编辑限制，以及原生 pose.select_all、armature.select_all 的 INVERT，使用可见且允许选择的骨骼上下文，保留原生撤销。编辑模式的反选以整根骨骼为单位，armature_select.cc 会连带选中相连父骨的尾点。若会写到范围外的父骨，整次让行。姿态模式沿用原有全选的多骨架范围。仅改变选择，不修改姿态或绑定。

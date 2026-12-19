# Windows → Animation Editors → 运动路径（物体）

Maya 2026 startup/WindowMenu.mel:560 与 startup/defaultRunTimeCommands.mel:12718–12723 调用 OpenMotionTrailEditor 打开轨迹编辑器。保留 maya.common.windows.animation_editors.motion_trail_editor 原身份，在 Windows 和热盒共用 window.motion_trail 入口。范围为 Blender 单物体运动路径，不能直接拖动轨迹编辑动画关键帧。保留原有轨迹叠加开关、清除与姿态菜单，不把洋葱皮或姿势空间变形编辑器映射为轨迹工具。

沿用 menubar_actions.OBJECT_WINDOWS 和视区来源保护，热盒释放后复核场景、视层和活动物体。仅物体模式下单选可编辑本地物体。object_edit.cc 的 motion_paths_recalc 也可能刷新已有骨骼路径，因此遇到有姿态路径缓存的骨架时保留原生属性页入口。弹出层不改布局、选择或帧，不自动计算。

沿用 Blender 原生动画可视化设置和 properties_animviz.MotionPathButtonsPanel_display。范围、步长、相机空间与显示控件直接编辑物体的原生 RNA，关闭弹层不会撤回已编辑的值。用户明确按下计算或刷新才调用原生 object.paths_calculate / object.paths_update，使用当前设置及原生撤销。不引入批量刷新、清除、强开叠加或新增动画。

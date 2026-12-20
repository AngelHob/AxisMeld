# R850 视区中的批注与已启用的 VR 插件图形

沿用 Maya createModelPanelMenu.mel 的 Plugins 分组、Plugin Shapes 子项和独立 Blue Pencil。补充 [R796](2026-12-20-displayplugins.md) 的空缺。Blender 的视图 Gizmo 没有全局的插件过滤层，但随附 viewport_vr_preview 在 View3DShading 提供眼位、控制器、地标和捕获标记四个开关。只在四个组和属性确由该扩展注册时允许切换。未安装、未启用和仅有说明页的环境保留灰项。

复用现有 Show、Space 菜单与同一个来源视区的勾选状态。子项只切四个 VR 图形，父项同时切原生三维批注。全部开启时点击关闭，混合时点击开启，失败尽力恢复开关。保留独立批注行和扩展原有四个开关。这里显示过滤开关值，仍受视图 Gizmo、叠加与设备可用性限制。不启动 XR，不改变对象可见性，不控制其它插件、原生导航和工具 Gizmo。

仅开发，交互验收随首版统一安排。

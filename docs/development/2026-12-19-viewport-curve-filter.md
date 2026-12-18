# 当前视图 Show → Viewport → 曲线

本机 Maya 2026 createModelPanelMenu.mel 在 131–136、2909 行切换并回读当前面板的 nurbsCurves。现有 Show 已有多边形、摄影机、灯光、NURBS 曲面、骨骼叠加、运动轨迹、All 和 None。沿用 2026-12-18-panel-show.md 的范围约束，不能把 Blender 物体类型过滤描述成只过滤某种样条。

仅替换原热盒的 Show → Viewport → NURBS Curves 行，校对固定路径、行 ID 和 ToggleNurbsCurvesOptionCmd。与原生视窗菜单统一改为“曲线（NURBS、贝塞尔、多段线）”。使用 SpaceView3D.show_object_viewport_curve，对应 rna_space_api.cc 的 OB_CURVES_LEGACY。整件 Curve 随类型显示或隐藏，包括混合样条。保留 Surface、Curves 毛发、骨架叠加和其他类型；不动 Playblast Display、控制点和控制笼。主菜单既有 Show/Hide 的显式命令不改。

只在 VIEWPORT_FILTERS 末尾追加枚举。沿用 axismeld.viewport_filter 和现有显示状态、模式限制。All、None 与视口预设已经包含 curve，无新状态。选择性属于独立的 object_type_exclude_select，切换显示不写入它，也不改变对象选择、隐藏、局部视图成员。恢复可见后仍遵守原选择限制。

待验。双视图放置混合样条 Curve、曲面和毛发。从 None 仅恢复曲线，菜单与热盒互切，核对另一视窗和锁选位不动。检查 All、命名预设恢复、旧显隐命令、热盒固定许可及原菜单位置。按要求全部后置。

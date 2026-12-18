# Display 显示与隐藏的对象类型边界

本轮六对命令保留灰项。Maya 2026 的 startup/defaultRunTimeCommands.mel 将它们交给 startup/buildDisplayMenu.mel 的 hideShow（331–440），ShowPlanes 直接按 ls -planes 显示。该逻辑以场景节点及其连接为依据。Blender 的 SpaceView3D 仅有对象类型过滤及若干叠加层开关，没有这六种角色的独立过滤位。

| Maya 显示与隐藏 | 实际目标 | 不可替用的现有能力 |
|---|---|---|
| Planes | sketchPlane 构建平面 | polygon_extras.py:167–174 的辅助平面属于普通 Mesh，无唯一角色。不能按名称、线框或禁用渲染猜测，也不能过滤所有网格或图像平面。 |
| Markers | positionMarker 位置节点 | 时间轴标记、运动路径、跟踪重建点和标尺均有不同用途。 |
| Deformers | 晶格、雕刻球、簇及非线性操纵器，另加包裹、线和蒙皮影响对象 | 已有晶格显隐仅覆盖子类。display.hide_deformed 与 display.show_deformed 处理被修改的几何体，目标不同。 |
| Clusters | clusterHandle | selection.hook_targets 可以选取 Hook 目标，但它们可为普通物体，不能以空物体类型统一隐藏。 |
| Nonlinears | 弯曲、扩张、正弦、挤压、扭曲和波浪操纵器 | 禁用 Simple Deform 等修改器会改变求值。全局操纵器开关影响无关工具。 |
| Wrap Influences | listWrapInfluences（222–240）从 wrap.driverPoints 取到的驱动对象 | 驱动物体也可能是普通网格，不能过滤所有网格或关闭被驱动者的修改器。 |

已有入口见 modeling_common.py:244–249、263、733–746 及 modeling_common_ops.py:551–594。独立 show/hide_type_lattice 等通过原生 show_object_viewport_* 赋值；display.viewport_* 为视区切换，反复调用还会翻转。RNA 定义见 rna_space.cc:6742。两条路径都无法区分同类物体的用途。保留现有命令和计数，不批量写 hide_set、hide_viewport 或修改器开关。以后若已有可靠角色数据且视区过滤能同步绘制和拾取，再考虑接入。

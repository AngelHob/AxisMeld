# NURBS 基本体与创建选项

Maya 2026 defaultRunTimeCommands.mel 和 performNurbsCone、Cube、Square 等脚本提供主行和选项。圆锥默认整圈无盖、半径 1、高半径比 2。立方体默认宽 1、长高比均 1。方框由四条三次单跨边构成，两向均 1。Blender 的 editcurve_add.cc 提供 8×2 有理圆柱、4×4 曲面片、圆、球和圆环。[Blender Add Curve Extra Objects](https://github.com/blender/blender-addons/blob/main/add_curve_extra_objects/add_surface_plane_cone.py) 的 GPL-2.0-or-later 圆锥实现需在圆环上选择及删除多排控制点。本批仅调用内置原语和 RNA，不引入扩展源码或依赖。

- 新物体位于游标，按世界 Z 向上。圆锥保留原圆柱权重与上下两排，顶排共点，底部开口。立方体同一 SURFACE 内有六张独立、夹持到边界的三次曲面片。方框同一 CURVE 内使用四段开放、端点夹持的 NURBS。独立边和片仅在空间中对齐，不共享控制点。
- 原有五个主行不变。选项可设圆、球半径，圆环按 Blender 固定比例设外半径，圆柱、圆锥设半径和高度，平面和方框设两向尺寸，立方体设三向尺寸。平面选项把原生弯曲面片展平。无历史、封盖、局部扫角或 Maya 材质适配。
- 限普通物体模式、当前可见且可选类型、可写本地集合。选项确认时重取来源和游标。临时建面只进入独占新物体编辑态，退出后核对原生控制网再赋值。异常移除新物体和无用户数据并恢复原选择，无法清理时保留撤销。外层一次撤销。解析入口 modeling_common.nurbs_option，选项登记 NURBS_OPTIONS，由 maya_options 共用。

待验：三个主行类型和控制点计数、立方体各面朝向、圆锥权重和顶点、平面四角、原五个主行不变、八组选项确认与取消、来源变动、隐藏选择、创建后撤销及恢复。暂缓所有验证。

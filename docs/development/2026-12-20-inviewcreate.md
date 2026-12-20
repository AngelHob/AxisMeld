# 额外网格基本体的视图内参数

在 [视图内编辑器](2026-12-20-inview.md) 的原生最后操作上扩展 AXISMELD_OT_m3_create。保留 REGISTER、UNDO、原种类顺序及 F9 的 kind 列表。每个网格种类只绘制并转交自身相关的 RNA 参数。其他类型仍只有种类。新增属性使用 SKIP_SAVE，避免下一次普通创建继承上一次调整。

| 种类 | HUD 与 F9 共用的 RNA 字段及默认值 |
| --- | --- |
| ICOSPHERE | subdivisions 2、radius 1 |
| GRID | x_subdivisions 10、y_subdivisions 10、size 2 |
| CIRCLE | vertices 32、radius 1、fill_type NOTHING |
| MONKEY | size 2 |
| PYRAMID | pyramid_sides 4、radius 1、depth 2、end_fill_type NGON |
| PRISM | prism_sides 3、radius 1、depth 2、end_fill_type NGON |
| SUBDIV_SPHERE | segments 32、ring_count 16、radius 1 |
| SUBDIV_CUBE / SUBDIV_PLANE | size 2 |
| SUBDIV_CYLINDER | vertices 32、radius 1、depth 2、end_fill_type NGON |
| SUBDIV_CONE | vertices 32、radius1 1、radius2 0、depth 2、end_fill_type NGON |
| SUBDIV_TORUS | major_segments 48、minor_segments 12、major_radius 1、minor_radius 0.25 |

沿用 editmesh_add.cc、object_add.cc 和 add_mesh_torus.py 中的创建参数。原操作用 EXEC_DEFAULT，跳过 invoke 的视图网格单位缩放。没有显式调值时沿用 CREATORS 及原生缺省。两种棱体仍调用圆锥创建，棱锥顶半径固定零，棱柱上下半径相同。分段数密集相乘的参数以原生界面软上限限制实时重做规模。所有 SUBDIV_* 继续附加同一二级细分曲面修改器，不改渲染级别、游标、对齐、选择流程或其他创建入口。

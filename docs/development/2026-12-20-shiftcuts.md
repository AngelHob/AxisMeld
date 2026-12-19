# 多切割从面上 Shift 拖出可调切片

[Autodesk Maya 2026 Multi-Cut Tool Options](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-B038B745-267E-4EDF-8201-EED826DC6837.htm) 的 Slice Tool 使用 Shift 跨面拖动。沿用已有刀具切片和两点切片，不增加几何处理。空闲的 Maya 持续刀具单独接 Shift 左键 CLICK_DRAG。RNA 的 CLICK_DRAG 对应 WM_types.hh 的 KM_PRESS_DRAG，原有中键快切入口一并修正该枚举拼写，仍仅中键松手直接快切。

只在 Maya 键图的 Knife 工具映射末尾增加该组合，不处理 PRESS 或 CLICK。活动工具、手势来源、布局、实际键图条目、未定制刀具模态、未运行其他刀具均须符合。已修改或冲突的常用编辑映射优先。Shift 轻点保留原选择，已有刀线由原模态先处理 Shift 等分与拖点，Ctrl+Shift 插环不变。

跨过 Blender 原生拖动阈值后从原按下位置发射裁剪射线，使用已有 Knife 编辑笼 BVH 及独显、仅选中和隐藏约束。要求实际面命中，不能用当前鼠标位置或附近轮廓补吸附替代。起点不合法或无可用面时在注册模态前清理本次临时数据并让行。按下和拖出均限制在来源区域。

进入后使用 knife_slice_begin 的左键分支，松开后仍可拖端点和整线，保留原视图变化保护、取消、确认、工具交接、复制和可见面设置。无额外操作器或永久选项。集中验收留意从面上和空白处拖动、极短轻点、先松 Shift、既有刀线、改键、独显、可调与中键快切的区别。

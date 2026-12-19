# 多切割预览颜色

[Autodesk Maya 2026 Multi-Cut Tool Options](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-B038B745-267E-4EDF-8201-EED826DC6837.htm) 的 Color Settings 分为刀线、顶点、边和面落点。Blender 的 knife_init_colors 对原顶点、刀线已有主题色，但边和面共用 TH_GIZMO_SECONDARY。首次悬停统一用 curpoint，且无面内指示。面命中后继续吸边、吸点时 KnifePosData 仍可能保留上一级指针，旧绘制可用内圈颜色盖住顶点。

沿用 Maya 预设和已标记工作区的内置刀具设置，用原生 PROP_COLOR_GAMMA 三通道色块，按刀线、顶点、边、面顺序放在原有设置区。默认浅青线、绿色顶点、黄色边、粉色面。已有工具属性用于悬停及新笔画，操作中使用启动时配色。未生成属性时使用同一组默认值。普通 Blender 界面、非工具调用和全局主题不改。

只读当前 KnifePosData、KnifeLineHit 和刀具已有切点缓存。顶点优先，其次边，最后实际命中的面。已落在边和面内的临时点依据原生拆边标记保留来源。悬空不制造面命中。首点、前后端点、切线交点、已切点与插环线复用同一组颜色。保持原本的深度、点径和半透明交点，以及橙色切片、红色重定位、约束轴、步进刻度和边高亮的单独语义。不开新绘制回调，不修改射线、命中、几何、原生主题或用户键图。

留待集中实窗观察首点到连续落点、沿线穿边、Shift 步进、面内与悬空、插环及切片、切回 Blender 原主题。

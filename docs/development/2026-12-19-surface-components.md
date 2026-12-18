# NURBS 曲面边界控制点选择 · 2026-12-19

## 命令辨析

本机 Maya 2026 defaultRunTimeCommands.mel 第 20414、20420 行分别调用 performSelectNurbsBorder 0 和 1。others/performSelectNurbsBorder.mel 第 21–35、83–86、125–151 行将四个方向的独立开关传给 nurbsSelect，出厂默认全开。[Autodesk Select menu](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-D1BBC051-0EE7-4A91-B4FF-2A369764EC8B) 区分整片曲面的边界控制点和当前 CV 选区的外圈。继续保留现有 selection.surface_cv_boundary，新增 selection.surface_border 及 selection.surface_border.options。

单个可见 Surface 编辑对象，限一片二维 NURBS。用 U 快变、V 慢变的控制网编号。First U、Last U 是首末列，First V、Last V 是首末行。主命令选全部非周期侧，选项窗口按本次勾选的并集替换可见选择。周期方向没有首末边，不将接缝当边界。隐藏点连原有选择位也不改。未勾侧、目标全隐藏、已完全一致时均取消，不清空选区，不多入撤销栈。总叠加层、曲面控制点关闭时不选。选项不写全局偏好，不记住上次参数。弹窗确认时核实源视区、场景、活动物体、曲面及编辑控制网身份。

## 复用边界

editcurve_select.cc 的 curve.select_row 按活动点和上次调用交替选择整行或整列，无法指定四侧。ED_curve_nurb_deselect_all 也会清除隐藏点的选择。RNA 直接逐点赋值不能验证活动点。仅在曲线编辑器增加内部操作，借用 select_bpoint、BKE_curve_nurb_vert_active_validate、ID_RECALC_SELECT 和 NC_GEOM | ND_SELECT。外层 Python 操作器保留一次撤销，内部调用不独立压栈。菜单和热盒按既有行 ID 对应，选项不抢主入口。

本机 startup/setSelectMode.mel 第 236–275 行中 Hull 是持续选笼，Lines 覆盖等参线和多种边，Points 选择编辑点，CurvePoints 与 SurfacePoints 都走参数点掩码。Blender 传统曲面编辑器只为 CV 提供点选择，单次选行不能当持续拾取，也不把编辑点或参数点解释成控制点。五项继续保留。查阅 [Curve Tools 操作器](https://github.com/blender/blender-addons/blob/main/curve_tools/operators.py) 的文件头 GPL-2.0-or-later，依赖 bpy、curves、intersections、surfaces 等，未找到可直接复用的传统曲面参数元素过滤器。[SurfacePsycho](https://github.com/RomainGuimbal/SurfacePsycho) 说明采用 Geometry Nodes 修改器体系，未核实可独立再分发的对应实现及许可。均未引入。

待集中阶段覆盖非方阵、四侧单选和联合、单轴周期、隐藏点选择保留、选项取消或过期、活动点失选以及一次撤销。此次未运行验证。

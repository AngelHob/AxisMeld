# 曲线端点延伸与曲线、曲面拆分选项

Maya 2026 的 performExtendCurve.mel 提供按距离及到点延伸。detachCurveToolScript.mel 与 detachSurfaceToolScript.mel 的参数 3 打开工具选项。本次在原选项格使用可实际执行的 Blender 控制点操作，正文仍为原来的交互挤出、拆分。AddPointsTool 不共享延伸选项。

- ExtendCurveOptions 在单条开放 Poly 或普通 NURBS 曲线上要求只选一个端点。沿世界空间最后一段控制边向外指定正距离。editcurve.cc 的 CURVE_OT_vertex_add 在 EXEC 时接受世界坐标，并在 ed_editcurve_addvert 中一次完成原生挤出和平移。Poly 产生直线段，NURBS 只保证控制边延长，不保证求值曲线长度、切线或形状。拒绝零边长、奇异矩阵和超出 RNA 范围或浮点精度的输入。
- DetachCurveOptions 与 DetachSurfacesOptions 选择 curve.split 或 curve.separate，分别在同一物体拆出样条，或分离至新物体。仅支持开放曲线连续端段、开放 NURBS 曲面连续整行或列的端带，拆后双方至少保留各自阶数的控制点，分界控制点两侧各保留一份。曲面两维各限 127，避开 adduplicateflagNurb 的 char 计数溢出。拒绝环、隐藏、零散选区、特殊 Bézier 节点制式的 NURBS，避免原生拒绝后留下部分修改。拆分按控制网进行，可能重算节点与手柄。
- 复用 curve_edit_options 的单一编辑物体、静态单用户、无修改器与无形态键检查。确认前复核视区、工作区、物体与数据、变换、控制点及选择。每次只执行一个原生命令，外层一次撤销。取消或预检失败不改数据。分离涉及新增物体，仅在全局撤销可用且非局部视图时提供。

后置验收包括两端与非均匀缩放、无有效选区、曲面两个方向、来源变化、取消和单步撤销。

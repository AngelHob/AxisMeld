# 控制点编辑选项

Maya 2026 的 defaultRunTimeCommands.mel 分别调用 insertCurveToolScript、insertSurfaceToolScript、smoothCurveToolScript、revolveToolScript 的选项模式。按 maya_menu_reference.py 的父行 ID、正文 RTC、选项 ID 与选项 RTC 四项同时匹配。只补既有正文的选项格，不改正文、创建工具和快捷键。

| 菜单行 | 选项命令 | 原生行为 |
| --- | --- | --- |
| curves.insert_knot | curve.subdivide.options · InsertKnotOptions | 对相邻选中控制点之间的线段设置切割次数，闭环含首尾相邻段 |
| surfaces.insert_isoparms | surface.subdivide.options · InsertIsoparmsOptions | 对相邻完整控制行或列设置切割次数，全选沿两向细分 |
| curves.smooth_a472376606_1 | curve.smooth.options · SmoothCurveOptions | 按次数重复 Blender 固定强度的平滑，开放曲线端点不动 |
| surfaces.revolve | surface.revolve.options · RevolveOptions | 对整条选中的开放 NURBS 控制行绕视线轴旋转一周，中心可选世界原点、物体原点或游标 |

依据 editcurve.cc。subdividenurb 细分控制网，可能改变 NURBS 形状，不承诺保形插节点。局部曲面沿完整相邻行或列插入，拒绝混杂选点。smooth_exec 只遍历 pntsu，故不扩展到二维曲面。另一个 SmoothHairCurves 控制段工具不变。ed_editnurb_spin 的权重补偿依赖观察平面，沿用 spin_invoke 的视线轴，不添加任意方向和角度。曲面开合正文已有 U/V 选择，不重复。

选项仅用于一个本地单用户编辑对象的一条可见样条。排除隐藏点、仅选贝塞尔手柄、形态键、修改器和动画。限制输入、输出控制点各 16384 个，细分或旋转后估算视图采样不超过 100 万个。切割和重复次数均为 1–32。面板显示预计控制网规模，确认时复核来源窗口、工作区、视层、编辑目标、选择、坐标及所需的旋转轴和中心。未确认不修改数据。原生操作同步执行，外层提供单步撤销。多次平滑若意外中止，保留已完成步骤的撤销并明确提示。无场景设置和后台轮询。

待后续逐项验收菜单及热盒绑定、选区变化、过大结果、开闭曲线、贝塞尔控制点、局部行列、全选曲面、旋转中心、取消和单步撤销。开发阶段不运行验证。

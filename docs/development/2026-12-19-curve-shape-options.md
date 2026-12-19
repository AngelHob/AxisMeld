# 曲线与曲面输出选项

Maya 2026 的 defaultRunTimeCommands.mel 用 cutCurve、intersectCurve、offsetCurve、loft、boundary、planar、extrude 各自的 ToolScript 选项模式。沿用 maya_menu_reference.py 的完整父行 ID 和 RTC 配对，包含 offset.offset_curve。FitBSpline 与 CurveFillet 正文已有容差和半径对话框，保持原状，不把默认参数直接写入用户几何，也不复制同样的选项格。

| 选项 RTC | 本次作用 |
| --- | --- |
| LoftOptions、BoundaryOptions | 两截面生成的独立 NURBS 曲面可设置 U/V 分辨率、反转 V。仅交换输出两行，不调换输入活动物体，不改变轮廓配对。分辨率只改变采样。 |
| PlanarOptions | 新建三角网格可翻转面绕序。贝塞尔和 NURBS 轮廓还可在临时数据上更改 U 采样，折线沿用原顶点。 |
| IntersectCurveOptions | 设置静态交点空物体的显示样式和大小。 |
| CutCurveOptions | 可只切活动折线的副本，输出两段。默认仍切两份副本，输出四段。三维求交、容差与端点排除不变。 |
| OffsetCurveOptions | 当前单用户二维曲线的局部有符号几何偏移，绝对设置，不创建副本。 |
| ExtrudeOptions | 当前单用户三维开放路径使用另一条闭合曲线作为动态截面，可启用原生两端封口。使用截面的局部 XY。保留截面，不替换既有其他倒角物体。 |

实现复用 surface_loft.build_rows、surface_planar 的独立求值与 CDT、curve_intersections 的切割与选择事务，以及 rna_curve.cc 的 offset、bevel_object 和 use_fill_caps。curve_bevel.cc 忽略截面的 Z，displist.cc 对开放路径生成端盖。封口不保证自交轮廓可用。限制扫掠的输入、采样乘积与依赖关系。编辑既有曲线数据会影响其视图和渲染，确认前明确显示作用对象。取消不写入。

单一临时对话框按固定动作分派。确认时复核窗口、工作区、视层、活动集合、物体、变换、控制点和相关数据，重新走原生前提。原件直接编辑检查本地单用户、静态和可编辑性。仅使用一次外层撤销。正文和既有其他脚本的默认调用不变。待验菜单及热盒方格、活动项切换、采样边界、原件保留、失败清理和单步撤销，开发期不运行。

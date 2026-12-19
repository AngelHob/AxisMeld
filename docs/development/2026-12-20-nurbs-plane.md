# NURBS 平面、方框和圆的交互放置

沿用 2026-12-20-planar-creation 和 2026-12-19-nurbs-placement 的协议。仅在原 NURBS 交互开关开启时接管 surface.create_surface、curve.create_nurbs_square 和 curve.create_nurbs_circle 三个正文。surface.create_circle 是 Blender 的另一种曲面原语，不接管。关闭开关或使用参数格仍走原游标入口，平面正文的默认原生面片也保留。圆环、按视图对齐时的球体和其余三维放置规则不变。

建模适配器传 primitive_type=CUBE、wait_for_input=True、axismeld_planar=PLANE/SQUARE/CIRCLE 和 axismeld_nurbs=ONCE/REPEAT。先确认当前原生操作器提供相应平面类型，避免旧程序误入立方体路径。继续使用当前 Maya 主视区、物体模式、可写可见集合、视区类型过滤与模态限制。原生端掌管有效底面、切换工具、连续放置和每次提交时的来源复核。

创建器仅接受有限的位置、旋转与正半尺寸，平面类要求 Z 比例为 1。平面沿用 4×4 端点夹持的平展 SURFACE。方框仍为同一 CURVE 的四段夹持 NURBS。圆使用 editcurve_add.cc 的 primitive_nurbs_circle_add，在唯一新建的 CURVE 内生成单位有理圆，保留八个控制点、三阶、循环和原生权重。非等宽的底面按对象缩放得到内切椭圆或矩形。沿用现有清理、选择恢复和单个创建操作的撤销边界。无网格中转，不新增键位、菜单、配置或计时器。

# 把曲线副本端点切向对齐至曲面

依据 Maya 2026 performProjectTangent.mel、projectTangentSetOptionVars.mel 和 [曲面切向对齐说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-0699A7EC-F589-4610-9859-7F6B411415CD.htm)。先选参考曲面，后选活动 NURBS 曲线。默认自动寻找唯一接触端，令曲线参数递增方向与曲面 +U 同向；选项可指定起点或终点、+V、反向、绕 U×V 旋转和控制臂比例。仅处理相切，不做曲率连续、曲面内曲线、历史节点或就地修改。

端点夹持的有理曲线端点切向由临近控制边给出。对正权重夹持曲面，在角点直接读相邻 U/V 控制边并按参数方向定号。另支持单位权重 2×2 平行四边形，在其有限区域内用解析平面坐标确定接点。仅接受原有接触，允许参考跨度百万分之一的舍入误差，禁止吸到远端、猜测多重交点、使用曲面离散网格法线。拒绝退化、重复端点、方向失效。旋转在世界空间进行，保留曲线阶数、权重及采样密度，只改变新曲线指定端的相邻控制点，接触端按舍入容差校正。物体为独立线形副本，不复制动画、材质和对象身份。

原生 curve_align 提供读取与创建，mathutils 用于方向和旋转。GitHub [NURBS-Python](https://github.com/orbingol/NURBS-Python)（MIT）提供通用求值，但此子集无需外部求解或引入依赖。breakTangentToolScript 与 smoothTangentToolScript 调用曲面编辑工具，CVHardness 涉及局部节点重数。Blender 的贝塞尔手柄切换已另有入口，无法充当这些操作，本批保留灰项。

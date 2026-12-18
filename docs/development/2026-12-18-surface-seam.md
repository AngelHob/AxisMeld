# 曲面接缝移动

Maya 2026 的 scripts/others/moveNurbsSurfaceSeam.mel 在周期方向检查均匀节点，将所选等参线取近到整数跨度，再循环移位控制网。Blender 编辑曲面可直接选一整行控制点。用控制列的 U 序号或控制行的 V 序号指定跨度，不把控制点坐标解释为曲面经过的位置。参数原点改变，几何与方向保持。已有曲线 Move Seam 限于一维 Poly 和 Bézier，保持原入口。

只开放一个本地、单用户、无动画或依赖的可编辑 NURBS 片，要求无隐藏控制点、所选完整行列唯一、对应方向均匀周期且跨度非零。拒绝局部行、端点与 Bézier 节点、形态键、外部驱动或约束等。复用原接缝命令的依赖检查和 ED_curve_bpcpy，分离目标存储，以原控制点整体带走权重、选择与编辑索引，保持原活动点。不写节点，不增加构造历史。参数相关贴图可能随接缝改变。

未见 Blender 内置的二维换缝操作。GitHub 检索到的[曲面结构说明](https://github.com/wlk-r-dev/blender-manual-4.5/blob/main/modeling/surfaces/structure.md)没有可复用的同义操作器。沿用仓内 GPL 编辑器原语，不引入第三方代码或许可。

集成时从受信注册表重生成菜单白名单，新增 surface.move_seam。独立验收用 axismeld_native_modeling.py --only surface_seam，在两个轴上分别拒绝残行，检查完整移位、权重与选择、重复执行拒绝和单次撤销重做。

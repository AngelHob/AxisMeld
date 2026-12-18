# 曲面编辑：中线断开切线与恢复

Maya 2026 的 ModEditSurfacesMenu.mel 和 defaultRunTimeCommands.mel 将三项置于 Surfaces → Surface Editing。surfaceEditorToolScript 使用 curveEditorCtx，breakTangentToolScript 和 smoothTangentToolScript 分别调用 breakTangent 与 smoothTangent。[Maya 2026 多点结说明](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Modeling/files/GUID-3CDB7E68-05B8-4546-965A-93D6F16B723D.htm)明确沿等参线插入重结时保形。已有 surface_seams 缝合不同曲面、surface_tangent 对齐曲线、surface_hull 选控制线。Bezier 手柄和网格平滑均不能完成曲面重结。交互式 SurfaceEditingTool 另行集成。

Blender 的 BKE_nurb_knot_calc_u/v 在 ENDPOINT 和 BEZIER 同开时会生成次数重结。没有独立可调用的曲面插结 RNA。[geomdl 的曲面结操作](https://github.com/orbingol/NURBS-Python/blob/master/geomdl/operations.py)按[上游 MIT 许可](https://github.com/orbingol/NURBS-Python#license)提供通用算法，但引入独立曲面表示也不能替代 Blender 数据写入。本子集仅用原生 Nurb 与中点细分恒等式，不引入代码或依赖。

- 物体模式单张本地静态无材质、无隐藏控制点、标准开放端点夹持曲面。选择固定 U 或固定 V 的 0.5 中线，沿该方向须三次且单跨。每条相应控制行四点等权，半径、倾斜及软体权重沿行一致。另一方向标准夹持。上限 64 × 64。
- 对每行四点在双精度中按 de Casteljau 对半细分，七点共享中点。结向量为 0×4、1×3、2×4，在归一化中线上不再强制切向连续，保留当下曲面形状至浮点精度。输出仍是独立 NURBS 曲面，原件不变。
- 只对相同结构的双跨曲面做逆操作。端点及两端相邻点反解出单跨四点后，再细分回七点，任一坐标超过单精度舍入容差即拒绝。已弯折的接缝不能靠近似拟合悄悄抹平。无跨曲面缝合、任意参数、多向同时断开或历史节点承诺。
- 复用原生曲面复制的场景、集合、可编辑性和变换条件，创建前完成全部计算。输出成为活动选择，保留原物体。外层对话框核对源视图、输入及控制网，内层不重复压撤销栈。

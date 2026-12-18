# 中央 CV 硬度副本

Maya 2026 的 ModelingCurvesMenu.mel、cvHardnessToolScript.mel 和 performhardenPointCurve.mel 将选取的曲线 CV 交给 hardenPointCurve，提供 Full / Off 多重性和保留原件选项。[Maya 多点结说明](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Modeling/files/GUID-3CDB7E68-05B8-4546-965A-93D6F16B723D.htm)给出尖角的用途。此适配仅针对明确的中央控制点，始终创建独立静态曲线副本。

Blender rna_curve.cc 的 Spline.use_bezier_u 触发 rna_Nurb_update_knot_u，调用 BKE_nurb_knot_calc_u。curve.cc 的 calcknots 在端点夹持下将内结按次数重复。对次数 p、控制点数 2p+1，恰好得到两跨，唯一内结重复 p 次，曲线通过第 p+1 个 CV，夹角由两侧控制段决定。关闭则生成标准等距单内结序列。全程使用原生 NURBS，不改控制点、权重或样条类型。形状和参数分布会变化，本动作不适用于保形插结。

- 物体模式选一条开放、端点夹持的本地静态 3D NURBS。只接二次五点和三次七点，分别固定第 3、4 个 CV。拒绝隐藏点、零权重、退化或共线的相邻控制段、形态键、动画、修饰器、链接和物体级材质覆盖。
- 主项 curve.cv_hardness 直接创建硬化副本。选项 curve.cv_hardness.options 说明中央 CV 与输出，允许从已有两跨重结恢复普通内结。已经是目标类型时不创建空变化副本。没有任意 CV 拾取、多 CV 处理或 Maya 历史节点。
- 保留数据块上的材质和控制数据，输出变换与原件相同。弹窗确认时重新读取来源、控制网和目标集合。采用原生单次撤销，失败仅回收本次新建的物体及数据并恢复原选择。

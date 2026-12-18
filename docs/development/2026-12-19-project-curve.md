# 曲线包裹投影

## 入口与依据

Edit Mesh → Project Curve on Mesh 和选项框共用「曲线包裹投影」对话框。固定命令 curve.project_mesh、curve.project_mesh.options，禁用最近命令重放。Maya 2026 的 performProjectCurveOnMesh.mel 按类型区分选择，逐对调用 polyProjectCurve，可使用视向或坐标轴，并有采样、容差和仅边交点设置。这里只做单对、单轴投影。

Blender MOD_shrinkwrap.cc 接受传统曲线。displist.cc 的 curve_get_tessellate_point、do_curve_implicit_mesh_conversion 和 curve_calc_modifiers_post 允许在求值折线生成后变形。设置 use_apply_on_spline=False，PROJECT 沿曲线局部 X、Y 或 Z 单向投射，默认为 −Z。使用 ON_SURFACE，零偏移，双面命中。只对 Blender 原有求值采样点生效，未命中点不动，段间可能穿过或离开表面。不会按三角形交点重建曲线，不增加采样或切网格，不支持相机视向或 Maya 历史节点。

## 操作边界

物体模式选一个传统 3D 单样条曲线与一个有面的网格，活动次序不限。首版限本地可见、无父级、无约束、无修改器和动画的普通物体，拒绝曲线厚度、锥化、轮廓、形态键、奇异变换及局部视图。选择、场景、集合、来源视窗或数据块变动时取消。弹窗展示来源和目标，直接取消不落地。

确认后向当前可写集合链接新曲线物体，复制曲线数据和世界矩阵，不复制对象来源或成员字段。只在结果上保留可编辑的 Shrinkwrap 修改器及目标关系。成功仅选结果，撤销一步，失败移除新建数据并恢复原选择。不宣称命中，完全未命中时也可调整修改器。原曲线后续编辑不驱动副本。目标网格后续运动仍影响结果。

## 留待集中验收

旋转后的独立曲线在网格上方，尝试局部正反方向，比较结果求值顶点与输入控制点、目标引用及撤销。再检查取消和换选不会产生数据。菜单和选项框统一通过 maya_options 的 modeling.edit_mesh → curve_option 解析。

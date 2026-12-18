# W/E/R 变换约束中的 Along Normals

结论是保留灰项。它保存约束求解方法，单独勾选不会启动沿法线移动。本轮不加新位、绑定或操作器，不改变当前滑移、吸附、Make Live 和全局设置。

## Maya 2026.2 的本机证据

- commonSelectionConstraintsOptionsPopup.mel 第 46–52 行把 Off、Edge Slide、Surface Slide 作为类型单选。分隔线下的 Along Normals 独立读取 xformConstraint 的 alongNormal 标志。setXformConstraintAlongNormal.mel 不切换类型。
- manipMoveProperties.mel 第 284–291 行把 Along Normals 和 Closest Point 放在同一双选控件内。MayaStrings 第 27221–27224 行分别说明按顶点法线施加约束和使用最近曲面点。manipMoveValues、manipRotateValues、manipScaleValues 分别在第 88、139、128 行读取同一标志。
- createGlobalOptVars.mel 第 210–211 行同时给出类型 none 和 alongNormal 默认开启。这两项可独立保存。MEL 没有展示底层求解器，无法据此断言 Edge Slide 也会使用该选项，或确认射线正负方向与多重命中的处理。

## Blender 的边界

transform_mode_shrink_fatten.cc 第 65–70 行把指定距离沿顶点方向累加到原坐标，不在目标曲面寻找交点。transform_snap.cc 的 applyFaceProject 第 409–451 行先投影到屏幕，再沿视线拾取。其最近点分支可作为 Closest Point 研究对象，但不能替代沿顶点法线的求交。现有 W 中键滑移由 vert_slide 或 edge_slide 生成拓扑候选，不提供这两种目标投影方法。

后续若接入持续表面约束，应先以曲面倾斜且法线不平行于视线的例子区分视线、顶点法线、最近点三种结果。进一步核实同一网格是否以操作前表面为参照、未命中和多交点如何处理，以及沿边时该开关是否有实际影响。仅在约束生效且具备对应求解能力时开放，避免改写场景吸附设置。所有实测后置。

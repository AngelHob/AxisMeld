# 匹配枢轴与烘焙枢轴的选项格

本机 Maya 2026 的 performMatchPivots.mel 可分别匹配旋转枢轴、缩放枢轴和方向。performBakeCustomToolPivot.mel 提供位置、方向或两者，bakeCustomToolPivot.mel 通过归零独立偏移并补偿位置、旋转来保留世界几何。Blender 的旋转和缩放共用原点，AxisMeld 的 D 操作已直接移动原点，不能重复烘焙同一偏移。

- `transform.match_pivots.options` 对应 MatchPivotsOptions。沿用正文两个独立静态网格的身份、层级和依赖检查，选定世界 X/Y/Z 中的一个或多个位置分量。仅修改非活动网格的共享原点，其他分量取自身原值。不会分别移动缩放和旋转枢轴，也不复制朝向。
- `transform.bake_pivot.options` 对应 BakeCustomPivotOptions。自定义方向沿用 W/E/R 的命名方向和已有原生单物体执行步骤。位置仅在用户已将变换中心设为 3D 游标，且游标与物体原点不同时开放，将所选世界轴上的当前游标位置写入物体原点。不改用户变换中心，不将世界原点当成缺省枢轴。两个操作互斥，避免二次提交失败后只写入一半。

两个选项格均只通过显式确认执行，打开与确认时重查来源、目标身份和参考值，空轴或所选轴没有位置差异时取消。位置使用 object.origin_set 的 ORIGIN_CURSOR，临时限定 selected_editable_objects 为移动对象并在 finally 中恢复游标。方向仍由 axismeld.bake_pivot_axis 校验并执行。单步撤销，世界几何保持原位，局部顶点、变换通道和依赖局部坐标的贴图可能变化。正文入口及其原有条件不变。

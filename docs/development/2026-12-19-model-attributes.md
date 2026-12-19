# 网格颜色限制与 NURBS 控制点权重

Maya 2026 scripts/startup/defaultRunTimeCommands.mel 的 AssignNewSet 创建并分配 vertexBakeSet，EditAssignedSet 进入 polyOpenBakeSetAE。Blender 普通颜色属性不包含该烘焙节点配置。scripts/others/setPolyColorKeyframe.mel 将组件转为面角再设关键帧。Blender rna_attribute.cc 中颜色数据只能在非编辑网格按层名及元素序号解析，编辑时长度为零。拓扑重排后相同路径可能命中错误面角。三行都保灰并说明具体原因，不拆共享数据、不创建烘焙或动画。

Maya SculptGeometryTool 是 artPuttyToolScript 的雕刻笔划，不能用平滑或调权替代。补充原生控制点工具时保留原命令 ID 和执行方式。editcurve.cc 的 curve.spline_weight_set 和 curve.smooth_weight 都操作软体目标字段 BPoint.weight，更正名称。curve.smooth 遍历 pntsu 而非 pntsu × pntsv，曲面项明示仅第一行。

Blender 原生 rna_curve.cc 的 SplinePoint.weight 映射 BPoint.vec[3]。曲线和曲面菜单各接一个模式限定入口，共用确认窗口。沿用 curve_edit_options._target 的单物体、单段、本地单用户、无动画和修改器、最多 16384 控制点的条件。仅改选中可见点的正有理权重，影响求值形状，保留空间坐标、软体权重、隐藏点和其他属性。打开时记录来源、控制网和选择，确认前比对，失效或无变化取消，写入失败回滚。一次原生编辑撤销。没有新增求值算法或依赖。

集中验收使用 R3 的 nurbs_weights。分别在传统 NURBS 曲线和曲面上确认实际写入，覆盖非首行、隐藏点与软体权重，区分旧命令，并拒绝在确认前更改选择。

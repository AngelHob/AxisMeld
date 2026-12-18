# W、E、R 自定义方向朝向所选点

Maya 2026 的 manipMoveOrient.mel、manipRotateOrient.mel 和 manipScaleOrient.mel 启动 scriptCtx 拾取一个点，恢复原选择，再以 pointPosition 调用各自的 orientTowards。目标可来自多个对象和点类型，方向取当前操纵器手柄。AxisMeld 沿用已有 Custom 的预选和命名流程，限定单网格编辑态，按顺序点选两个顶点，以首点到末点为新方向的正 X。保留选择与当前枢轴，原有操作中心不一定在首点。没有二次拾取、手柄跟踪、烘焙、定位器或跨物体取点。

## 边界

仅纯点域允许。选择历史必须恰好有两个有效的可见顶点，允许二者相连时关联选中一条边。禁止组件隔离中取范围外旧选择、重合点和失效世界方向。按现有规则拒绝奇异、镜像、剪切和多对象编辑。启动命名和确认时均读取有序顶点及坐标，选择顺序变化即取消。场景、来源视窗、工具槽和对象矩阵沿用已有检查。

transform.create_orientation 的双点逻辑复用边方向，含边界绕序和法线约定，不能保证正 X 随有序点。orient_axis 用于指定变换轴，不能发布命名方向。给现有内部 transform.axismeld_create_orientation 增加默认关闭的 toward_point 开关，直接取当前 BMesh 选择历史，以物体世界线性变换作用于局部差向量。复用 createSpaceNormal 得到正交架，将法向列轮换到 X，以接近世界正 Z 的方向作上方，平行时沿用 Blender 后备方向。addMatrixSpace 仅追加。原生命名冲突、矩阵检查、工具槽更新与撤销路径不变。只保存命名方向，不记录位置或持久点身份。

## 待整合

移除 tool_hotbox.custom 对 point 的禁用分支，保留 SW 位置。命令 custom_axis.move.point、custom_axis.rotate.point、custom_axis.scale.point 进入原热盒可信表。集中阶段比较正反点序、相连边和孤立点、非均匀缩放和竖直方向、取消及一次撤销。开发时不执行。

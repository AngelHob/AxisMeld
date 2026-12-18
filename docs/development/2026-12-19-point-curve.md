# 曲线端点钩挂约束

Maya 2026 的 Deform → Point On Curve 在 defaultRunTimeCommands.mel 中调用 performPointCurveConstraint。pointCurveConstraintPreset.mel 读取所选曲线参数点、节点或编辑点，调用 pointCurveConstraint，并选中结果定位器。选项包括保留原曲线与点权重。AxisMeld 的 Parameter Tool 与 Arc Length Tool 只读数值，沿曲线布置物体用的 Follow Path 由路径驱动物体，均不承担这个变形操作。现有 deform.hook_selected 为编辑态多点共用一个带偏移的 Hook，保持原行为。

## 保留原件的端点子集

物体模式选一条静态、未修改、非闭合且启用 Endpoint U 的 3D NURBS，只有一条样条，权重为正，不使用 Bézier 节点。对话框按曲线方向选起点或终点，明确使用原生 Hook。这样选到的控制点也是曲线端点，任意内部 CV 没有这项保证。仅支持单个端点，始终保留原件，初始强度为 1。没有 Maya 内部参数求解、重拟合、任意点权重或多定位器联立解。使用者后续可在原生修改器调整强度。

在当前可编辑集合创建独立曲线副本和空物体，选择空物体，源对象与路径动画设置不变。Empty 在端点的世界位置，Hook 绑定一个控制点索引，关闭衰减。依据 MOD_hook.cc，初始逆矩阵为控制器世界矩阵的逆乘以曲线世界矩阵，在指定 object 后写入，抵消初始变换。displist.cc 将 Hook 用在细分前。后续修改样条拓扑应检查原生索引绑定。对话框前后按源视区、物体、曲线数据、集合及端点重新核对，变动取消。创建过程中出错清理临时对象并恢复原选择。正常由操作器统一负责一次撤销。

## 集中阶段待验

带旋转和非均匀缩放的开放曲线，分别取首末端。初始副本无偏移，移动控制器带动对应端点，另一端及原曲线保持。检查取消与撤销、闭合和非端点夹持样条拒绝。开发阶段不执行。

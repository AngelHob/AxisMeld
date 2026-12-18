# 变形菜单的单组刚性平移副本

Maya 2026 startup/defaultRunTimeCommands.mel 14645 行附近分别调用 tension.cmd_create 和 solidify.cmd_create。Autodesk 的 [Tension](https://help.autodesk.com/cloudhelp/ENU/MayaCRE-CharacterAnimation/files/GUID-C633BBDB-36A7-4DB0-A519-F553626ACECC.htm) 要按连接关系约束相对边长。Blender Laplacian Deform、Corrective Smooth 和 Laplacian Smooth 已有入口，均不能提供该张力求解。[AN BlueFox](https://github.com/harisreedhar/an_bluefox_extension) 提供 Find Mesh Tension，依赖 Animation Nodes，检测张力不等于校正拉伸。Tension、TensionOptions 保持灰项，不引入依赖。

[Maya Solidify](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-CharacterAnimation/files/GUID-A8CCAFCD-D38D-4FE2-9CBD-7C3ED221F7E6.htm) 让指定区域在变形后保持形状，与网格加厚不同。沿用 Blender 原生节点做可编辑的单组平移跟随。只接 Solidify，显示为「单组保形副本（仅跟随平移，不跟随旋转）」。不模拟多岛、组件标签、旋转拟合、局部缩放与绘制权重。

限一个可见本地单用户静态网格，一个已启用、无外部原点的 Simple Deform。活动顶点组为 0/1，至少三个成员且存在组外顶点。多个不相连区域也按一组整体移动。组内权重无渐变，拒绝保留属性冲突。确认显示源物体和组名，允许设置副本在世界 X 的偏移。只把新建副本链接至当前场景根集合，不参与渲染，不切换选择。单次撤销。

mesh_data_update.cc 在形变前生成 rest_position，仅在独立副本开启。原生 Attribute Statistic 在所选顶点上求变形后位置减原位置的平均值。Set Position 仅给该组设置原位置加平均位移。组内任意两点差向量不变，组外保留原变形。若关闭副本的原位置属性，Exists 防止写入无效位置。应用时复核目标、组及变形，核对副本实际点位，失败只回收新建数据。

待验弯曲、扭转、非均匀缩放、静止解、同名冲突、过期确认、取消/撤销和重新打开。开发期不运行宿主或测试。

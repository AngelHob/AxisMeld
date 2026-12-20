# Muscle 菜单内的活动变形骨骼组

[Autodesk Maya Muscle](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-CharacterAnimation/files/GUID-90B5E302-8DAA-4780-BCD6-FB9C60FF9E05.htm) 按点储存黏附、滑移、松弛、抖动等多类影响。当前 Blender 工程以唯一 Armature 修改器的变形骨骼同名顶点组为可明确定义的子集，所有入口注明活动变形骨骼组，不假定普通组或胶囊体拥有 Muscle 数据。Apply Default Weights 继续禁用。原生自动权重会重新分配多个组，[GitHub 的 Generate Muscle System](https://github.com/Himadri-Tech/Blender-Add-ons/blob/main/README.md) 使用自己的软体和固定组，均不能还原上述默认影响，没有引入外部代码。

物体模式仅支持本地独享、可见、无隐藏组件的网格。拒绝修改器遮罩同名、组锁、共享网格、非变形骨骼、属性冲突及不明确的绑定。原入口以活动网格为目标，确认时复核视区、选择、骨架、组、拓扑和权重快照。保留其它组，不自动归一化。操作前提示同组所有使用者均会看到更改。

- 绘制复用 paint_reduce_weights 的原生模式切换和返回。禁止自动归一化、多组、对称、遮罩及姿态模式冲突。只进入绘制，不自动落笔。
- 镜像复用原生 vertex_group_mirror 单组交换，用户可选局部 X 或拓扑，不切换左右骨名。
- 传递仅从另一个所选网格上同一骨架的同名组按完全一致的索引拓扑传入。明确替换后方可写入。缺失成员移除。
- 导入导出复用 weight_io 的 .axweights.json，导出不覆盖，导入只接受完全同名同局部几何，不自动创建组。文件写出独立于场景撤销。
- 修剪复用 skin_weight_plan，仅活动组可写，其余变形组作为锁定影响，严格小于阈值且保留最后一个正影响。复用单组写入和回滚。

# R819 动作约束网格快照

Maya 2026 的 AniVisualizeMenu.mel 与 performSnapshot.mel 有创建、按播放段或指定区间、时间步长及更新方式。defaultRunTimeCommands.mel 的 EnableSnapshots 和 DisableSnapshots 交给 doEnableNodeItems 管理 snapshot 求值。已有运动路径只画轨迹，分布点轨迹和 PC2 也不能作为可独立求值的分帧网格。此处提供真实的 Blender 子集，名称标明动作约束及选中范围。

## 复用原生动作求值

Blender constraint.cc 的 actcon_get_tarmat 在 use_eval_time 下无需目标，用 eval_time 在起止帧间求值已有动作槽。对每个新对象使用 REPLACE、起止同帧、eval_time 为零。action.cc 的 what_does_obaction 和 object.cc 的 BKE_object_workob_clear 会从默认变换构造工作物体，所以未键平移和欧拉角须为零，未键缩放须为一。仅允许一层一个键帧条带的直接 XYZ 位置、欧拉角及缩放，无修改曲线、驱动、NLA、父级、约束、增量、形态键、网格修改器及时间重映射。只支持单一本地可见网格。通过原生 FCurve.evaluate 读取各帧静态值，拒绝非有限值、零尺度、无姿态差异及超预算输入。创建和重新开启后按实际依赖图矩阵核对，若与预期不符则回滚。

在 Visualize 的原创建行及选项格显示确认，默认按播放段，选项可改帧段与步长。最多 32 份、累计 200 万顶点、400 万面角。新建单独集合与一份独立网格供这些线框对象共用，不复制动画到对象、不参与渲染、不改原物选择、当前时间或源动作内容。每个约束增加原动作的一个引用，源动作编辑会联动，后续更换源物动作槽不会切换既有约束。保留原生大纲的集合、对象选择与删除，不实现按名称清除或联删网格、动作。

## 暂停和更新

Modify → Evaluate Nodes → Snapshots 限明确选中、同状态的受管对象。暂停前缓存该帧位置、欧拉角、缩放并静音约束，恢复时解除静音。Visualize → Update Snapshot 仅更新选中的暂停副本，更新后仍暂停。只维护对象上的小型签名，记录约束、动作槽、姿态、对象名和网格名等，重开后仍可按原生数据辨认。复制、改名、改约束、调整基础姿态或绑定外部依赖后拒绝接管。每次确认前重新核对，失败只清本次新建数据或恢复本批原值。没有持久回调、切帧、磁盘缓存或新文件格式。

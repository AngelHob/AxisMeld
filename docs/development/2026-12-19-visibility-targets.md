# 蜡笔物体和 IK 目标的分类操作

Maya 2026 的 defaultRunTimeCommands.mel 中，SelectAllStrokes 选择 stroke 的变换，Hide/ShowStrokes 和 Hide/ShowIKHandles 分别调用 hideShow 的 strokes 和 ikHandles 分类。这里按 Blender 可操作的物体限定对应范围。

* Strokes 对应完整 GREASEPENCIL 物体，包括空蜡笔物体。选择复用当前视区 selectable_objects，保留锁定、局部视图及无匹配时的原选择。隐藏和显示不改笔画、图层、批注或曲线。
* IK Handles 与“选择 IK 目标物体”共用当前视层骨架上有效、未静音、有正影响的 IK 约束判定。只取直接物体目标，排除自身和子目标，不沿极向目标、父子或约束链扩展。显示时逐个核对目标物体类型过滤，不能假设控制器全是空物体。只在执行或确认名单时查找约束。
* 显隐复用 visibility_families 与 _LayerVisibility。限当前视层的可编辑本地物体，同层视图共享。局部视图、独显、局部集合下拒绝。隐藏只改当前可见目标，显示需可见集合路径，包含手动隐藏项的名单必须确认且仍匹配。保留现有回滚和单步撤销，不改集合、全局开关、约束、渲染或模拟。
* Hide/ShowJoints 继续保留参考项。隐藏 Armature 影响整套控制器，PoseBone.hide 也不受单一视层限制。仅需在视区控制绘制时已有 Show 的 Joints 及姿态模式 Alt+A。

待集中验收检查手动隐藏与名单变更、混合类型 IK 目标、无效约束、隔离及跨视层可见性。

# R838 为丢失驱动面的受管蒙皮建立替代副本

Maya 2026 的 scripts/muscle/cMuscle.mel 中三项命令有不同的对象与故障。

- cM_checkForInvalidMuscleObjects 检查 worldMatrixStart 及部分类型的 meshIn 输入断开，并要求确认是否重新生成。Blender 只接可确定的引用断开，明确限定为受管蒙皮的 Surface Deform 目标为 None。目标由用户另选，不按空间距离和名称推断原驱动面。
- cMuscleWeightDefaultUI.mel 的 cMuscle_fixStickyBindUI 向 cMuscleWeightDefault -fixsticky 传递选定组件。rna_modifier.cc 中 is_bound 仅读取 verts 是否非空，不能判断单个绑定点是否异常，保灰。
- cMuscle_prepareRelax 清除 smoothData、relaxData 并调用 cMuscleRelaxSetup -gen。当前受管代理没有此类数据，通用平滑和原生全量重绑均不替代该操作，保灰。

deform.repair_muscle_target 要求物体模式，活动物体是唯一受管蒙皮网格，具备无目标、完整权重、非稀疏、未遮罩的受管修改器，另选一个可独立用作驱动面的受管代理。拒绝共享、动画、受限选区、失效来源、其它修改器或角色不确定的副本。复用 muscle_bind._source 的控制关系与求值几何检查。确认前复核视图、帧、对象、选择、几何和修改器。原绑定是否仍留内存仅用于识别对话框期间的变化。

沿用 muscle_rest._create 的底网复制、独立身份和原生绑定流程。仅对新副本调用 bind，沿用原衰减。副本位于原位、不渲染，保留原件、选择和旧组件，失败清理副本并保留必要的撤销路径。现有清理入口仅移除旧组件，正常重绑仍需有效原目标。

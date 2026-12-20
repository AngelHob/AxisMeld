# R835 将表面偏移叠加到已有骨架结果

参考 [Autodesk 相对粘滞说明](https://download.autodesk.com/us/maya/2010help/files/Skin_Deformation_Relative_Sticky_deformation_.htm)、[设置步骤](https://download.autodesk.com/us/maya/2010help/files/Skin_Deformation_Set_up_Relative_Sticky_deformation.htm) 和本机 Maya 2026 cMuscle.mel 第 4155–4224 行。目标是在骨架给出的结果上叠加局部形变，避免把底网位置重复加入。Blender MOD_surfacedeform.cc 在满强度时把输入点推到目标位置。将两个修改器直接串联会丢失上游姿态。复用原生 Geometry Nodes 的 Object Info、Sample Index、Set Position 和开关，不改原生求值器。

1. 选择一个完整受管 Surface Deform 蒙皮和一个单 Armature 网格。网格需同一底网及点序，强制比较局部坐标、边、面角和面起点。创建独立禁渲染副本，刚体变换跟随骨架蒙皮对象。仅在副本上增加实时节点。
2. 相对模式在骨架蒙皮当前点上添加受管表面当前点减底网点的位移。非相对模式改用表面点位置。两者共享同一个原生布尔输入，可在修改器或选中此类副本后从菜单设置。只覆盖一个表面输入和一个骨架结果，没有 Maya 多肌肉影响归一化或局部方向传递，操作标签写明实际行为。
3. 保护输入网格、受管标识、动画、点序与共享关系。运行时三路拓扑计数不符时回退到原始底网。数量相同的重新排序无法实时识别，界面告知保持顺序；下次请求切换时重新比较底网。无帧回调、外部包或修改原绑定。

待验 MB-17 覆盖仅骨架、仅驱动面、同时变形、原生开关改动、父级变换、删除输入、同点数换序与撤销。

仅开发，交互验收随首版统一安排。

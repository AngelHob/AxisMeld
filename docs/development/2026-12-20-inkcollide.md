# R818 蜡笔笔画的内部点阵吸引

Maya 2026 scripts/paintEffects/setLineModifierFillObject.mel:8–41 将一个网格连至 lineModifier.inputMesh，限定占据吸引点；单选已有修改器时解除引用。它与材质填色和动力学碰撞分开。Generate 的 make_collide 已由 hotbox_generate._INK → ink_tubes._push 使用 GREASE_PENCIL_SHRINKWRAP 的 OUTSIDE，保留原入口。

- 新增 set_modifier_fill_object（PfxSetLineModifierObject）。活动单层蜡笔加一个闭合、法线朝外静态网格，明确确认后向蜡笔添加有名称的原生几何节点修改器。限独立可写、本地、可选、单帧直线段笔画，最多 4096 笔和 32768 点。复用现有网格封闭性与输入快照，禁止覆盖其它堆栈。单选已连接蜡笔可只清空目标，保留数值和节点；之后再选两者可复用空槽。
- node_geo_mesh_to_volume.cc、node_geo_distribute_points_in_volume.cc 和 node_geo_proximity.cc 提供全部几何运算。取目标相对蜡笔的实际几何，按包围盒对角线 48 体素、约 16 个间隔采样内部高密度点。间隔随尺寸动态缩放并设下限。Set Position 仅作用于原命名层，且必须有有效最近点。目标断开、网格过薄或简化后没有点时，原位通过。强度 0 到 1 线性插值。默认仅视口，保留笔画、材质、选择与网格，不写全局设置。
- 这是当前与以后同名层笔画的动态点阵吸引。OpenVDB 体素化是近似，受体积简化、网格细节及局部缩放影响；不模拟生成式管线、碰撞、刷子生长或占位避让。原生节点可用，无需额外软件。延后到热盒释放，弹窗与确认复核来源、层、材料与几何。断开只写受管节点组的对象输入。

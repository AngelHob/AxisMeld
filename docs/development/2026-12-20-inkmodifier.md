# 蜡笔钩挂修改器

GitHub 检索 Blender Grease Pencil 的碰撞与体积吸引，返回的 [RNA 手册映射](https://github.com/dfelinto/blender/blob/master/release/scripts/modules/rna_manual_reference.py) 和 [3D 工具目录](https://github.com/naranyala/awesome-3d-modeling-math-physics) 未提供可直接集成的对应实现。没有引入外部依赖。

[Create a Paint Effects modifier](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-381B2EB7-93F5-437C-BD0D-2E46FA6EBAF7) 说明可用外部体积局部影响笔画形状。[Generate Paint Effects menu](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-B275CE35-A54A-4312-BFA3-3B4411DCB0CD) 还区分真正的曲面碰撞和填充物体内部吸引点网格。Blender 的 Shrinkwrap 不能代替这两项，保留灰项。Create Modifier 明确标为蜡笔钩挂，只取局部变形能力，不宣称笔刷颜色、体积填充或动力学。

采用 MOD_grease_pencil_hook.cc 的原生 GREASE_PENCIL_HOOK。当前活动蜡笔的可编辑无变换活动层，当前已有图画。单独选择时按图画局部包围盒中心创建球形空物体，也可另选一个本地普通空物体。使用 tree_node_filter 只作用该层的各帧，强度与平滑衰减半径交给原生修改器。空物体图标仅指示控制点，不代表精确作用边界。按 object_inverse × target_world × parentinv 公式设置绑定逆矩阵，初始变形为单位变换，不写原笔画。

只在物体模式下允许，保持可见性、独立来源、当前视区和已选身份，拒绝有现存修改器或复杂依赖的对象，控制物体须无父级、驱动或约束。热盒释放后按原视区复核并弹窗，确认再比较帧、层、对象矩阵、画点摘要和集合环境。一次撤销，失败时只移除新加的修改器和本次新建的控制空物体，不删除用户已有物体。

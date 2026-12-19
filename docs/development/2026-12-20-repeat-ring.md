# R267 在指针处重复 Blender 圆环

Shift+G 已能从历史中读取十种原生网格创建器。圆环在 scripts/startup/bl_operators/add_mesh_torus.py，由 AddObjectHelper 提供位置与对齐，不具备 C++ 基础体的 enter_editmode。将它作为单独的白名单项目。来源需对应内置 AddTorus 类型，读取两种半径模式、主副段数、半径和 UV 开关；外径与内径模式下让宿主按原公式解算。旋转使用上次的姿态，位置重新投射到当前参考表面或网格。沿用当前物体模式、视区、可见集合和拾取限制。

保持原生 bpy.ops.mesh.primitive_torus_add 所有权，不复制建模代码。由于原生圆环会服从偏好“创建后进入编辑模式”，该偏好开启时不接管重复圆环放置，也不临时改写偏好。其余基本体继续沿用自己的参数和撤销。

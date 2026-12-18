# Mesh Display 的四个法线选项框

本机 Maya 2026 scripts/startup/ModelingMeshDisplayMenu.mel 将 Average、Reverse、Set to Face、Soften/Harden Edges 的主命令和 Options 分开。现有顶栏与热盒都有主命令，四个附属选项框未接。只替换原选项，核对父项、子项、命令及所属菜单，不添加平行菜单项。

| 选项 | 复用的 Blender 编辑网格命令 | 可调参数 |
| --- | --- | --- |
| Average | mesh.average_normals | 自定义法线、面面积或角点角度，后两种可调权重和阈值 |
| Reverse | mesh.flip_normals | 默认反转面朝向，可仅反转自定义角点法线 |
| Set to Face | mesh.set_normals_from_faces | 保留锐边 |
| Soften/Harden Edges | mesh.set_sharpness_by_angle | 角度阈值、保留已有锐边 |

参数、范围及默认值来自 editmesh_tools.cc 与 editmesh_set_sharpness_by_angle.cc。按角度只处理所选两侧有面的流形边，锐边标志不保证覆盖自定义法线。遵循原生编辑选区，未引入 Maya 构造历史、锁法线或新几何算法。保留原主命令与快捷键。选项独立调用，不可自动重放。不在打开窗口时写属性或网格，确认时重新核对来源、编辑对象、选择和原操作可用性，外层负责一次撤销。

待验。顶栏和热盒四个选项各走一次取消与确认，核对普通反转和仅自定义法线的绕序区别、三种平均参数、保留锐边、临界角和撤销。复核选区变更、非编辑上下文、无对话框执行拒绝、主命令原行为、中文与热盒许可。固定许可及覆盖率由集成时统一处理。全部验收后置。

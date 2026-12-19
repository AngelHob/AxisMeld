# 对齐物体的选项格

Maya 2026 的 ModObjectsMenu.mel 直接调用 performAlignObjects 1，故 `maya.common.modify.snap_align_objects.align_objects.options` 的 RTC 为空。performAlignObjects.mel 提供 Min、Mid、Max、Dist、Stack，世界 X/Y/Z 及选择平均、最后选中两种参考。本项仅处理前三种位置对齐，默认中心和 X。现有 `transform.align` 与 Blender 原生其它参考方式保留。

`transform.align.options` 调用 `axismeld.align_objects_options` 的 INVOKE_DEFAULT。Blender 的 object.align 遍历选中物体写 location，包括活动参考自身，且 Selection 用合并包围盒中心。新入口复用同文件 bl_operators.object_align 的 worldspace_bounds_from_object_data，按旋转、缩放后的实际网格顶点计算世界界限。其返回值的 Z 顺序与 X/Y 相反，逐轴取较小值、中心或较大值。默认采用固定活动参考，完全不写它。另一种参考明确为各选中物体对应位置的算术平均，活动物体也参与移动。一次确认只平移勾选的世界轴，不写旋转、缩放、游标、变换偏好或网格数据。

只处理同一来源视区内两个以上可选、本地、静态非空网格。拒绝父子关系、实例、修改器、动画、约束、刚体、形态键、自动插键和原点编辑等复杂状态。允许共享网格几何，禁止跨场景移动物体。界限求值只在打开与确认时进行。确认重查原窗口、视区、工作区、视层、活动基准、完整选择、变换、锁和世界界限。移动目标在所选轴锁定时整批取消。写前算完全部位置，失败恢复，单步撤销。

待集中验收包括非对称旋转网格的 Z 正负边、两轴组合、活动基准锁定不动、平均位置、选区变化、空轴、取消和撤销。

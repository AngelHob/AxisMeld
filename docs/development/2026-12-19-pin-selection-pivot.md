# 在工具设置内固定组件枢轴

参考 [Maya manipPivot 的 pinPivot](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Tech-Docs/CommandsPython/manipPivot.html) 与 [旋转工具的 Pin Component Pivot](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Basics/files/GUID-C2D0F80C-812B-465D-A634-DB6ECFABFCB3.htm)。AxisMeld 沿用 Blender 同一编辑网格的选择、原生 Gizmo 和本视图区的组件枢轴缓存。固定只由用户主动启用。工作区、视图和工程文件不新增任何持久属性。

- 在 W/E/R 右侧工具设置中提供固定、重置方向、全部重置。用户先用 D 或 Insert 放置。固定后切换点边面、重选或短暂清空选择都保留这个世界位置及方向。空选时不绘制变换手柄，仍可解除固定。
- 平移、旋转、缩放确认时复核变换启动时的选区和固定状态。固定时移动组件，世界枢轴留在原处。重新用 D、Insert 可以主动移动固定中心。取消固定后普通放置随移动工具平移，有选区时保留当前位置，再改选时恢复原生中心。
- 拓扑更换、切对象、离开编辑、局部及独显边界、撤销丢弃。与 Maya 的跨物体固定有差异。独立于物体模式 D、工具通用中心和已有自定义方向。
- 待验含空选、四视、切换域、撤销、原拓扑下选区变更、分割和合并、改选期间在途操作。后置运行。

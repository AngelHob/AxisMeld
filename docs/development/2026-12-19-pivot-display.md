# 变换中心显示

本机 Maya 2026 的 buildDisplayMenu.mel 第 1030 行及 defaultRunTimeCommands.mel 第 5315–5330 行分别切换旋转枢轴、缩放枢轴和选择手柄。buildSelectComponentMM.mel 第 141 行还支持单独拾取选择手柄。Blender 的 display.origins 已控制原点圆点，另有单独的变换中心模式和手柄。沿用 2026-12-19-match-pivots.md 的数据边界。

只增一条 display.transform_center（Transform Center (Rotation and Scale) / 变换中心（旋转和缩放共用）），保留 ToggleRotationPivots 和 ToggleScalePivots 两个检索名，菜单合并为一个勾选。Selection Handles 继续禁用。新标记是当前选区的 Blender 共用变换中心，不模拟两个独立位置，不接受拾取。开关是 SpaceView3D.axismeld_transform_center 的运行时状态，默认关闭，按视区而非场景保存，不操作对象、原点、工具参数、首选项和撤销。

仅启用 Maya 工作区的物体模式。view3d_draw.cc 在原生像素叠加阶段调用 ed::transform::calc_pivot_pos，沿用当前中点、包围盒中心、活动项、游标计算。要求当前视区有可见且选中的可编辑活动对象。独立原点没有统一中心，关闭叠加、显示变换手柄、变换进行中、导航、投影或裁剪失败时也不绘制。标记为空心描边菱形，中心留给原点。该图形在几何表面之上绘制，不显示深度或遮挡。

最近点或几何采样均不需要。活动项与游标使用直接定位，中点及包围盒通过 Blender 原生对象基列表计算，每次实际显示开销随当前视图层物体数增长，不读取大网格点面，也不在编辑模式请求 BMesh。无额外定时器和跨帧缓存。

待验旋转与缩放共用一行及检索别名、中英、个人配置，双视区和局部视图、游标与多选、原点及手柄避免重叠、导航和切模式、默认关闭和关闭后恢复、三维区投影及高 DPI、非 Maya 工作区与兼容界面不显示。按约定暂不编译与实测。

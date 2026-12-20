# R583 投影中心（移动）

复用 [Maya 状态行吸附入口](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-86E5CEDA-4100-40AE-8F95-346206CF8456) 的操作位置。当前视图的吸附条在点与激活参考曲面间加入 view_center，使用 SNAP_VOLUME。无对应快捷键，提示不追加分隔点。沿用自定义显示、活动目标回显、来源复核及右键菜单；Blender 共享体积吸附独立保留。

W 的 Snap 下方列表在点之后增加 tools.move.snap_menu.view_center，命令 tool_snap.view_center。两处读取同一个 SpaceView3D.axismeld_snap_target，选中 CENTER 再点写 OFF。旧宿主按静态 RNA 枚举判断支持。只有物体模式或网格编辑能开启，模式改变后保留状态行解除途径。沿用已有视区重绘，不写共享设置。

明确只作用于普通移动，取鼠标射线上最近同一网格的前后表面中点，单层无厚度不命中。此目标优先于 X/C/V/J 和 Live；不复用其它三个目标的临时键优先提示。实际求交和优先级由原生端处理。不改变径向手势或新增按键。

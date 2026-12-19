# 按相机显示菜单与热盒

Maya 2026 的 startup/buildDisplayMenu.mel 中 doPerCameraVisibility 和 buildPerCameraVisibilitySubmenu（1510–1579 行）将选中项分为相机和其余物体。沿用现有 Display → Per Camera Visibility 的六行、顺序与分隔线。AxisMeld 不从自由视图回退到渲染相机。未选择相机时，仅源视区明确处在相机视图才使用该相机。

| 原 RTC | M3 命令 | 原生 action |
| --- | --- | --- |
| SetExclusiveToCamera | display.camera_exclusive | EXCLUSIVE |
| SetHiddenFromCamera | display.camera_hide | HIDE |
| CameraRemoveFromExclusive | display.camera_remove_exclusive | REMOVE_EXCLUSIVE |
| CameraRemoveFromHidden | display.camera_remove_hide | REMOVE_HIDE |
| CameraRemoveAll | display.camera_clear_camera | CLEAR_CAMERA |
| CameraRemoveAllForAll | display.camera_clear_all | CLEAR_ALL |

共用 view3d.axismeld_camera_visibility。仅物体模式，原生 poll 限 Maya 布局与键图、普通实体或线框视图。前四项通过 EXEC_DEFAULT 即时应用，原生端从视图层选中标志读取目标，包括受本过滤器隐藏的物体。后两项只允许 INVOKE_DEFAULT 确认，禁止非交互执行和最近命令重放。热盒清除等待松键，检查同一窗口、视区、场景及目标相机。清除本场景全部规则不依赖选区。

仅本次会话中同场景的交互相机视图共享规则。保留选择和大纲，不写工程或渲染，不入 Ctrl+Z。可在自由视图重新选择相机和目标，执行移除命令恢复。待集中验收时检查选中多相机优先、自由视图无相机时拒绝、两窗口同场景联动和清除取消。

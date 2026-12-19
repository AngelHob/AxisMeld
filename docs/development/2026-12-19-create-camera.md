# Create · 摄影机、目标与上方向

Maya 2026 的 performCamera.mel 调用 cameraMakeNode.mel，双节点以世界向上向量定滚转，三节点改用眼点上方两个单位的定位器。对应 CreateCameraOnlyOptions、CreateCameraAim、CreateCameraAimOptions、CreateCameraAimUp、CreateCameraAimUpOptions。保留单摄影机正文。

新入口用原生 Camera、Object 和 Empty，不调用 object_camera_add_exec。后者会把新摄影机填入原本空的视图或场景摄影机槽。新建物体放进来源视层的活动集合，摄影机位于游标，单机沿用视图朝向。带目标时初始朝世界 +Y、上为 +Z，避免俯视图上下轴重合。双节点用 Track To，局部 -Z 瞄准、Y 朝世界上方。三节点用 Damped Track 瞄准后叠 Locked Track，锁定局部 Z，局部 Y 朝 Up 在垂直于视线平面上的投影。依据 constraint.cc 的 locktrack_evaluate。定位器均无父级，可独立移动，不模拟 Maya 节点组。用户之后应避免目标与眼点重合、上方向与视线共线，此时滚转没有唯一定义。

物体模式、来源三维视图、可写本地场景及活动集合。排除局部视图、局部集合和隐藏、禁止选取或过滤的目标。选项仅控制新透视摄影机焦距、裁剪和定位器距离。弹窗确认前无数据写入，确认时重取原窗口、工作区、视层、视区、活动集合、游标及所用朝向。对不再可表达的控制点间距拒绝创建。先建未链接数据及约束，链接后检查视层可见与可选，最后选中新摄影机。失败只移除本轮新建数据并恢复原选择，整体一次撤销。不设置渲染摄影机、不切换视图、不改现有摄影机。集合若在其他视层复用，遵循 Blender 原生集合可见性。

待验三种创建、控制物独立移动、普通和摄影机视图、取消、切换来源、失败清理及撤销重做。开发阶段未运行。

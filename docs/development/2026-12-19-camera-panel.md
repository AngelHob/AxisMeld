# 面板中的相机直达

Maya 2026 buildPerspLookthruMenu.mel 与 buildOrthoLookthruMenu.mel 按投影类型列出已有摄影机，lookThroughModelPanel 在来源面板查看。AxisMeld 的 Panels 已保留原生 Cameras、Look Through Selected、自由视角和循环摄影机，但无法不改选择直接指定列表中的某一台。增加一个动态分组子菜单“通过摄影机查看”，不改原生菜单与热盒分区。

仅在 Maya 面板物体模式、单个未锁定且非局部或 XR 的视区中启用。只显示当前可见的 PERSP 与 ORTHO 摄影机，按投影分组，标记当前镜头。使用来源窗、区、空间、屏幕、场景及视图层身份，执行时重新解析当前可见对象，复核对象与数据的 session_uid、投影和显示名。已删除、同名替换、改名、投影改变和失效来源均取消。当前相机已在看时不改变同步设置。

复用 camera_views.cycle 的实际执行段，用原生 view3d.object_as_camera 及临时 active_object 覆盖，仅先启用来源视区 use_local_camera。切换可通过原生视图退出，原有场景相机、真实选择、其他视图与镜头数据均不写。切换后同现有循环命令一样，来源视区使用独立摄影机；恢复跟随场景需取消本地摄影机。保持现有 Blender 原生控制。避免将 lock_camera 反向语义冒充 Maya 变换锁，也不拿时间书签代替视图书签。

待统一验收双视窗、未选摄影机、同名链接、失效项、局部/四分屏/锁定、循环与已有选中摄影机入口。
接入点选用现有 Cameras 分组内的 draw_camera_display，仅紧凑 Maya 视图显示动态子菜单。勾选表示当前正通过该镜头查看，标签单独标出场景渲染摄影机和本地摄影机。

# R677 关闭代理镜像预览选项

Maya 2026 startup/PolygonsSubdivideMenu.mel 的正文与参数格分别使用 UnmirrorSmoothProxy 和 UnmirrorSmoothProxyOptions。原 others/performUnmirrorSmoothProxy.mel 有六个方向。AxisMeld 仅管理本会话的预览镜像，参数格用于选择关闭后保留显示方式、仅显示原物体或同时显示原物体和线框预览。默认保留显示，不删除修改器，不重建或更改网格。

沿用 modeling_mesh 的独立参数命令声明，模式 UNMIRROR_OPTIONS 与正文 UNMIRROR 分离。只在物体模式经 INVOKE_DEFAULT 带撤销打开，禁止直接执行与最近命令重放。可用性复用 smooth_proxy.COMMAND_POLLS 和正文已有提示。

将准确的父行 ID 和 RTC 加到 maya_options._MESH_BOXES，沿用 _fixed_pair 核对两项 ID 及 RTC，自动加入 DIALOGS。热盒 m3.mesh.unmirror_smooth_proxy.options 和顶栏 maya.modeling.mesh.smooth_proxy.remove_subdiv_proxy_mirror.options 均解析为 mesh.unmirror_smooth_proxy.options，不新增正文、手势或重复列表项。

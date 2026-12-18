# View → Camera Attribute Editor… / 相机属性编辑器

Maya 2026 的 createModelPanelMenu.mel 调用 showPanelCameraEditor.mel，查询来源面板的摄影机，再显示摄影机形状。热盒使用当前面板已有的 maya.pane.view.camera_attribute_editor，标题栏“视图”菜单在创建和循环摄影机前显示同一入口。限定物体模式稳定摄影机视图，读取 View3D.camera，支持本地摄影机。自由视图不猜场景摄影机。

现有 property_navigation 面向活动对象，menubar_actions._open_editor 用新窗口打开指定编辑器。这里复用相同的原生 WM_window_open 路径，直接开普通独立 Properties 子窗，将新页固定在 Camera 数据并设为 DATA。buttons_context.cc 的 buttons_context_path_data 明确支持 RNA_Camera 根。无选择、激活物体、切换渲染摄影机或写场景操作。后续手工编辑作用于原生共享数据。窗口及固定状态遵循 Blender 布局保存规则。

标题栏沿用菜单所在的视窗，点击时复查绘制时的摄影机与数据标识，并复用同一个显示函数。热盒仅在真实松键后执行，沿用面板复制对来源和菜单的复查，再核对点击时的摄影机对象与数据 UID。优先唤起同场景已打开、固定在相同数据、无搜索的 DATA 页，其他固定或未固定页不改。原页改变用途后不强制接管。失焦、取消、换区、换摄影机、无效菜单均不执行。无通用命令分发或重放。

开发窗口使用渲染摄影机 A、本地摄影机 B 和活动网格 C，热盒松开前换 B 的数据不会开窗。正常松开显示 B 的 DATA 页，标题栏同一操作器能拒绝 A 的过期标识并再次唤起 B 的原窗口。原选择和渲染摄影机未变化。

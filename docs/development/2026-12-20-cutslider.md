# 摄影机切镜导航（时间轴）

Maya 2026 scripts/startup/buildPreferenceMenu.mel 第 61 行以 ToggleCutView 控制 Cut Slider。startup/defaultRunTimeCommands.mel 第 4347–4375 行切换 Cut View，另有 cutViewStep 正反向切换镜头和 cutViewExpand 调整显示。initialLayout.mel 的入口依赖 Animation in Context。Blender 没有这套外部镜头数据，本功能只提供本场景已绑定摄影机标记的区段浏览、上一个与下一个区段定位，不合成外部镜头、修改镜头长度或重映射快捷键。

顶栏与热盒在 Windows → UI Elements 原行使用 display.cut_slider。默认关闭，开关只在当前主窗、工作区、屏幕和底部时间轴会话有效。借用时间轴已有标题行，放在播放菜单与场景范围之间，避免占用 space_action.cc 的帧率至当前帧间滑轨。宽窗可直接逐段切换；窄窗只留区段搜索。时间轴折起时保留原有标题和范围布局，不写工作区数据、工程属性或用户偏好。仅点击才读取时间标记，禁用时无标记扫描、后台任务或界面重绘循环。

R240 负责维护 TimelineMarker.camera，此处仅读取。按 BKE_scene_camera_switch_find 使用实际绑定且未禁止渲染的摄影机，忽略未绑定标记，同帧以原生列表首项为准。只列由真实标记起始的区间，至下一标记前一帧；按预览或场景范围裁剪，包含范围开始前延续进来的镜头。首标记之前不补造区段，即使 Blender 在首帧之前可能用第一个镜头。时间重映射时不推算切点。列表显示帧范围和摄影机名，可搜索；跳转仅用 scene.frame_set，原生同步可切换场景和渲染摄影机，不改选区、绑定、标记或播放范围。拒绝播放、渲染、无有效镜头、来源失效和选择期间区间变化。

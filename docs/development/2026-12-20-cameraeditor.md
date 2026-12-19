# 摄影机与时间标记（按帧切换）

Maya 2026 的 startup/WindowMenu.mel 第 678 行和 startup/defaultRunTimeCommands.mel 第 6859 行打开 cameraSetEditor。others/relationshipEditor.mel 第 2018 行将摄影机接到指定层，另有 sceneData。Blender 现有 window.stereo_editor 和 window.stereo_group_editor 调整摄影机立体参数，继续保留。Windows → Relationship Editors → Camera Sets 原行改以实际功能显示 Blender 的摄影机与时间标记关系。只按时间切换，不做 Maya 分层合成和物体集分配。

顶栏和热盒共用 window.camera_markers，经 OBJECT_WINDOWS 复核来源和活动项，原会话松键后打开。物体模式、可编辑本地场景、停止播放和渲染后，按帧列出已有时间标记、摄影机及标记选择。跳过时间书签。仅打开时及最终确认时抓取标记记录，菜单不构建全表。用临时行号定位，优先唯一已选标记。只读浏览和取消不写，另有明确的定位、绑定两项。定位使用 Scene.frame_set，不改变物体或标记选择。

anim_markers.cc 的 marker.camera_bind 可能创建新标记并取消旧标记选择，故对指定行直接使用 rna_timeline.cc 的 TimelineMarker.camera，沿用其依赖更新和窗口同步。scene.cc 的 BKE_scene_camera_switch_find 也可能在首标记之前使用第一个镜头。确认框说明作用于场景及渲染镜头，可能立即切换。只能绑定当前明确选中、未禁用渲染、可见可选的活动摄影机到指定的未绑定普通标记。不覆盖、不删除，不碰同帧多标记、被锁的标记或越界帧。只写一条原生关联，支持撤销。重读场景、视图层、当前帧、活动项、标记身份、帧、名称、选择、绑定、锁定及原摄影机，过期拒绝。

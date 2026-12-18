# 时间轴播放速度与同步

Maya 2026 TimeSliderMenu.mel 的右键播放速度区分实时、自由和按实时上限播放每帧。Blender 原生 TIME_PT_playback 已有“同步”属性，时间轴右键和播放按钮旁的 TIME_PT_playback_options 尚未提供。沿用现有同步属性，新增两处共用的菜单，保留原生播放弹出面板与独立的项目帧率入口，不增加时间轴常驻按钮。

仅在 Maya 布局的 TIMELINE 显示。通过原生 prop_enum 读取和设置当前 Scene.sync_mode，选中状态跟随场景。同一场景中的其他编辑器继续使用各自原生界面和该场景的播放策略。播放时允许按 Blender 原生方式切换，不停播、不跳帧重启。选择动作本身不写当前帧、范围、循环、声音开关、fps 或 fps_base。

- FRAME_DROP 对应实时目标，负载高时允许丢帧，不保证稳定速度。
- NONE 播放每一帧，过载会减慢。Blender 仍用场景帧率驱动，不提供 Maya 自由不限速或倍率。
- AUDIO_SYNC 沿用原生音频同步，仅在正放且能取得有效声音时钟时按音频定位。保留 JACK 下已有的倒放限制。

依据 rna_scene.cc 的 sync_mode 和 screen_ops.cc 的原生播放计时处理。显式指定同步方式的播放操作仍有自身优先级。不增设第二套计时或场景状态。

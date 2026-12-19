# 三维视图的时间导航

本机 Maya 2026 的 hotkeySetup.mel 与 namedCommandSetup.mel 绑定 PreviousFrame、NextFrame、PlaybackToggle 和 GoToMinFrame。AxisMeld 时间轴已有相同的逐帧、播放暂停、跳到范围起点和相邻关键帧操作。三维视图区仍缺同样的按键路径。复用 screen.frame_offset、screen.keyframe_jump、screen.animation_play、screen.animation_pause 和 screen.frame_jump，沿用当前场景、播放范围、关键帧过滤和全局播放状态，避免读取或重建动画曲线。

只在 Maya 三维内容区，物体、网格、曲线、曲面、晶格和姿态模式下生效。Alt 加逗号或句号，按一次前后移动一帧，长按遵循系统重复。Alt+V 切换播放和暂停，Alt+Shift+V 回到当前有效范围起点，按住不反复切换。播放或模型工具占用状态沿用原生 poll 和已有事件转交。不要改写时间轴、图像、曲线编辑器、文本输入或非 Maya 布局的键图。保留 Ctrl、Shift 及 Ctrl+Shift 组合现有语义，用户改键优先。

时间轴与视区共用同一组原生动作。保留两者的可用区域判定、已注册操作器名称与既有名称映射。按用户确认，逗号和句号在视区跳上一或下一关键帧。原来的变换方向、枢轴点饼菜单在视图菜单使用 Blender 原生调用，同时在快捷键编辑器保留两条可绑定命令。解绑新的按键让出原来饼菜单的键图，原生布局直接走自己的键位。在物体模式，四个方向键默认按 Maya 走层级，原来的上下扩缩选择与左右逐帧保留菜单、快捷键编辑器和时间轴入口。已定义的用户键优先，不能在没有可走层级时意外切换帧或扩缩选择。开发结束后再依次核对关键帧和逐帧区别、预览范围、播放切换、已有键位及原生后备。

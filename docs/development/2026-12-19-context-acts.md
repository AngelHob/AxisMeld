# 物体右键菜单的显示与绘制

本机 Maya 2026 dagMenuProc.mel 1593、1856 对目标的形状切换包围框细节级别，保留无关覆盖。2657 对非高亮目标调用 makeLive。2274–2275 通过 defaultRunTimeCommands.mel 2026、19033 进入绘制选择和三维绘制工具设置。菜单调用者负责校验原视区、右键目标、活动物体与选择未变，不能代选或让历史命令无目标重播。

- Make Live 沿用 snap.live_target。原生 view3d_axismeld_views.cc 的 live_poll 要求 Maya 布局下非局部视图的单一可见静态网格，单用户、有面、无父级、动画、形态键、修改器、约束、实例生成及刚体。已有有效目标时再次执行会清除本视图目标，包含指向其他网格的旧目标。此时菜单应明确写“清除移动吸附目标”，用 view3d.axismeld_live_clear.poll() 判断。不改全局吸附。
- Paint Select 沿用 selection.paint，即当前域的 builtin.select_circle。物体模式画选物体，组件域另有现成入口。工具设置沿用现有工具箱，不打开 Artisan 属性窗口。
- context.object.bounds 仅处理当前视层实际只选中一个可编辑网格，含局部视图外的选择也计入。沿用 display.bounds / display.hide_bounds 和原生撤销。只在 BOX 且 TEXTURED ↔ BOUNDS 间切换，避免将用户线框、实体显示或其他包围形状恢复成默认值。保留额外显示框、材质、几何和渲染设置。此项改变物体显示，在共享该物体的其他视图也生效。
- context.object.paint_3d 仅由物体模式进入 Blender 的纹理绘制模式，要求上述单一可编辑网格有面且显示实体或纹理。沿用 paint.texture_paint_toggle 和原生撤销。paint_image.cc 会刷新绘制槽、初始化笔刷并按原生方式同步图像编辑器。命令本身不画笔触、不建图、不选择替代画布。是否已准备好可绘制的目标由原生界面提示，后续用户实际绘制可能影响共享图像。

退出纹理绘制通过 Maya 工作区视窗按钮行“交互模式 → 物体模式”（space_axismeld_view.py draw_buttons 的 object.mode_set）。隐藏栏可从 space_axismeld_layout.py 或 space_axismeld_dock.py 的 header_choice 恢复。原生布局使用 space_view3d.py 的模式下拉。Industry Compatible 的 Object Non-modal 虽有数字 4/5，但视区显示键和个人映射优先级可能改变，不依赖它们或绘制模式下的右键热盒退出。

独立模块只有两个新 ID，无新增操作器、状态、快捷键和启动注册。待统一验收单选开关与撤销、局部视图外同时选中、非默认显示保护、绘制进入和从两种布局退出、移动目标清除与画选域。

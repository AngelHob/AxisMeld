# W/E/R 视区步进设置

Maya 2026 的 others/manipMoveProperties.mel、manipRotateProperties.mel 与 manipScaleProperties.mel 用 snap、snapRelative 和 snapValue 分别保存各工具的关闭、相对、绝对与步长。在 Blender 三个默认 ToolDef 中共用一处绘制，直接绑定当前 SpaceView3D 的模式和数值。关闭时保留数值，距离与角度交给 RNA 单位换算，缩放 0.1 表示倍率增减 0.1。保留原生工具朝向和组件枢轴，不改顶栏或共享工具设置。

只在 Maya 工作区及对应键图、工具页的 UI 区域显示。普通面板限当前可见 3D 区域。area.cc 将独立页的 WINDOW 压到一个像素，此时只接受原生 Area.axismeld_tool_source() 返回的确切来源，核对父窗口、工作区、场景、视层、可见视区、模式与工具，不以窗口尺寸或唯一候选猜测归属。没有来源时不画，浮窗控件直接绑定原视区 RNA。

普通宽度并排显示模式和步长，窄栏折成两行。状态提示说明目标吸附优先、绝对移动基于当前坐标系中心，以及旋转和缩放仅在单个静态物体沿单一本地轴时使用绝对值，其余沿用相对步进。

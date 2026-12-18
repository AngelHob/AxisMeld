# 从大纲框显视窗所选对象

Maya 2026 的 OutlinerEdMenu.mel 提供 Reveal Selected，fitPanel.mel 在大纲里定位选择，createOutlinerPanelMenu.mel 调用筛选菜单。AxisMeld 现有大纲已保留 F 定位活动行、视图层对象与内容筛选、仅选中对象、相机类型开关和同步选择。space_axismeld_quick.py 也已支持从视窗定位大纲活动项。此处补反向入口，作为 AxisMeld 的操作便利项，不改 Maya 或原生 F。

在 Maya 布局和键表、视图层大纲的物体右键末尾，复用快速集反查的 origin 和 recheck，不增标题按钮。命令按执行时视窗当前选择框显，行对象必须仍在该视窗的有效选区中。关闭同步选择时禁用。过滤文字、类型、状态、选择与焦点均不改，不查集合目录，不在菜单绘制时遍历场景。

沿用主菜单的同窗口最大可见 3D 视区，绘制时固定目标。没有同窗视区时不跨窗查找。场景、工作区、视层、行身份、撤销世代或目标失效则取消。四视图、相机视图、锁定对象或光标、非物体模式、存在模态操作时不执行。由 viewport_actions.frame_available、原生 poll 和 view3d.view_selected 处理框显，不扩选子级，不加场景撤销步骤。视图平滑及历史沿用原生行为。

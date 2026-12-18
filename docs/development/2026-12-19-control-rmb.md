# 编辑曲线、曲面与晶格时的右键控制点入口

Maya 2026 的 others/dagMenuProc.mel 按对象给出 latticePoint、controlVertex、bezierAnchor、hull 等选项。曲面等参线、参数点和编辑点与控制点是不同选择域。当前 AxisMeld 的参数选择在物体模式工作，不通过编辑菜单悄悄退出编辑模式。已有控制点编辑态直接沿用 Blender 的当前对象、选择和活动点，不按鼠标位置重选。

不改键表、C++ 或热盒会话。原 context.component_hotbox 仅面向 Object Mode 和 Mesh，Q/W/E/R 在 Curve 和 Lattice 已有各自优先级。Blender 通过 wm.call_menu 调用 VIEW3D_MT_edit_curve_context_menu 和 VIEW3D_MT_edit_lattice_context_menu。沿用 space_axismeld_layout 的 prepend 和卸载回收，在原菜单顶部加入当前域控制点子菜单和明确的物体模式按钮，保留原菜单内容、附加组件注入和自定义键位。用户从 APP 键或其它方式打开同一菜单也会看到这两个入口，不创建另一套右键默认手势。

仅 Maya 布局与键位同时启用、非全屏主 3D 视区、编辑对象与模式一致时显示。提供原生选择菜单、曲线连通样条及手柄显示，曲面控制点和控制笼显示、按既有活动点选行列、曲面控制边界，晶格点与笼显示。显示开关复用原 M3 可用性与设置值，保留叠加关闭时的控制点恢复途径。控制点不可见时禁用新增的选择操作。原生上下文其余绘制不继承新行的操作上下文。

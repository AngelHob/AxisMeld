# 曲面编辑控制网格

本机 Maya 2026 startup/defaultRunTimeCommands.mel 中 toggle -rotatePivot、-scalePivot、-selectHandle 为分开的显示项。Blender 单一原点显示已有 display.origins，选中轮廓已有 OUTLINE。No Geometry 使用 toggle -state off -geometry，原有边界框模式仍有几何替代显示，整物体隐藏又影响选择，均不接到此项。

选用 Maya Display → NURBS → Hulls（toggle -hull）。仅对应传统 Surface 编辑模式的控制网格显示。Blender draw_cache_impl_curve.cc 从可见相邻控制点构建两个方向的已有线批次。overlay_curve.hh 对控制点和控制网格分别绘制，后者按深度分两遍。直接跳过这两遍的提交，保留 CV 与实体显示，不改控制点选择、隐藏、几何或网格叠加层。不扩展到混有 Bézier 的 Curve，不以手柄显隐代替 CV 或壳线。

沿用 View3DOverlay.flag 的空闲第 20 位，以负标志表示隐藏。旧视区为零时保留原生显示，按已有布局保存，无新数据块和结构字段。面板级作用范围，与 Maya 按物体的切换有区别。仅在叠加开启、二维 NURBS 网格确有可绘制线时允许切换。已有 NURBS 建模精度、法线及原生控件不变。

待统一整合时移走对应灰项并让菜单和热盒读取同一勾选。待验包括两视区独立显隐，旋转视图观察前后线，控制点仍可拾取，既有选区不改变，退出编辑和仅有单行控制点时不开放。当前不运行验收。

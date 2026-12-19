# 摄影机滚转轴心显示开关

沿用 2026-12-20-guideflags.md 的视区运行时存储。SpaceView3D.axismeld_film_pivot 控制 Film Pivot 参考标记，表示 Blender 当前视区的滚转轴心。标记以区域中心为准，与 Film Origin 的光轴参考点独立。开关不提供轴心编辑，不改变摄影机变换或渲染。

使用 axismeld_field_guides 现有字节中的第 2 位 V3D_AXIS_FILM_PIVOT，初始为关。读写不影响第 0、1 位，沿用同一视区重绘回调，不写工程、不参与动画、不更新依赖图、不增加撤销记录。菜单与绘制由各自入口处理。

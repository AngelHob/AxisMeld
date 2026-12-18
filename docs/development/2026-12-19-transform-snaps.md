# W、E、R 标记菜单中的原生吸附

Maya 2026 translateMarkingMenuImpl.mel 的 W → Snap 依次使用 manipMoveContext 的 snap、snapLivePoint、snapLiveFaceCenter 和下方普通行 snapRelative。rotateMarkingMenuImpl.mel 与 scaleMarkingMenuImpl.mel 分别在操纵器上下文切换 snap 及 snapRelative。Blender 没有这些独立的工具状态。

本机 rna_scene.cc 的 ToolSettings.snap_elements 由同一 snap_mode 位集支持，transform_snap.cc 的 transformModeUseSnap 与 initSnappingMode 分别读取影响范围和总开关。Blender 提供单独的 FACE_MIDPOINT，transform_snap_object_mesh.cc 的 cb_snap_tri_faces_midpoint 通过 corner_tri_faces 找到原面再算面中心。普通 FACE 是投影到任意面位置，不能替代面中心。共享顶点和面中心不锁定 Maya Live 专用对象。

沿用 W 子环原方向和下方列表，目标明确标记共享，绝对网格 GRID 与相对增量 INCREMENT 是独立的目标选择，保留空南向。目标设置不打开磁铁、不重置影响范围或基点。选择目标限已有单目标 GRID、INCREMENT、VERTEX、FACE_MIDPOINT 四者之间，任何多目标、单独投影、其他自定义策略均不覆盖，提示改用 Blender 标题栏。仅改当前场景 3D 工具设置。总开关与各变换的「影响」复选项独立，勾选仅表示相应标志，不代表总开关也已打开。E、R 的相对选项继续禁用，绝对网格不能当作绝对旋转角或绝对缩放量。

无新增状态、操作器、键位、临时改写或自动开启。transform_axismeld_snap.cc 中临时按键优先级和释放恢复、transform_mode_translate.cc 中 Move 的 Live 目标优先规则原样保留。工具菜单操作不得进入可重复命令历史。运行时复读相同上下文和原生选项。中央适配、提示与热盒白名单由主线合入。

待验覆盖标题栏双向同步、保持关闭磁铁时改目标、多选策略保护、禁用行、已有 X/C/V/J 与 Live 交替。开发阶段不运行。

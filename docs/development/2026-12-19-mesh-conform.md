# Mesh → Conform 贴合当前视图的吸附目标

Maya 2026 的 defaultRunTimeCommands.mel 9061–9072 调用 performPolyConform 0/1。performPolyConform.mel 与 drInit.mel 的 dR_conformToLiveSurface 使用 Live 表面，默认沿源法线、偏移 0，选项另有最近点及有符号偏移。已有 deform.shrinkwrap 使用第二个选中网格、最近点和 0.05 偏移，继续独立保留。ConformPolygonNormals 仍属法线一致化。

首期仅物体模式。先在同一视图设置 Make Live，再单选另一张源网格。用 SpaceView3D.axismeld_live_object() 读取目标，禁止从名称、选择次序或第二个选中项推断。仅本地非共享、静态、无修改器或形态键、正向等比变换、无隐藏组件的普通网格。每件最多 25 万点、75 万边、100 万面角。源仅属于当前场景。菜单阶段不遍历顶点，执行时核对有效几何；弹框另锁定窗口、视图、场景、物体与网格身份、变换、位置和连接关系。

mesh.conform 直接执行，mesh.conform.options 进入同一操作器的 show_options 对话框。仅会话内复用最近成功设置。使用 Blender SHRINKWRAP 的 PROJECT 双向源顶点法线或 NEAREST_SURFACEPOINT，ABOVE_SURFACE 沿目标法线偏移。按 shrinkwrap.cc 中两种计算空间分别换算世界距离为源或目标局部距离。后续改变比例遵循原生修改器行为。法线漏投的顶点原位保留，整件无位移、求值异常或结果无效时撤掉本次新增项。

成功保留可编辑的动态修改器，影响视口及渲染，基础数据和选择不变。取消吸附目标不会解绑已有修改器，撤销或移除修改器可恢复。没有组件子集、编辑模式、单独烘焙或 Maya 历史节点。待验覆盖双向、最近点、负偏移、改目标后拒绝、漏投及撤销。

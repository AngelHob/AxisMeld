# R21 拍屏对象类型显示

仅为 render.opengl 增加隐藏且跳过保存的 axismeld_playblast_types。默认 -1 继承整个视窗，0 到 65535 为显式显示位，依次是网格、旧曲线、曲面、融球、文字、Curves、点云、体积、骨架、晶格、空物体、蜡笔、相机、灯光、扬声器和光照探头。协议位与 DNA 物体类型编号不同，逐项映射并只替换 object_type_exclude_viewport 的对应位。

## 来源和寿命

仅交互模式且 animation、view_context 为真、非序列编辑器、传入非负值时覆盖。window_playblast.py 已按具体 3D WINDOW 捕获来源。显式覆盖须在创建输出、停止其他作业和分配离屏资源之前核对当前窗口、屏幕、区域归属及 RegionView3D。无效则报错取消。该分支不经过 ED_view3d_context_activate 的最大视区回退，也不经 ED_view3d_context_user_region 在四分区里改选其它方向。普通拍屏保留原路。

只在原有 OGLRender 额外保留输入整数。ED_view3d_datamask 与每帧 ED_view3d_draw_offscreen_imbuf 调用各自以 dna::shallow_copy 借用当前 View3D，计算掩码后传副本。相机切换与逐帧求值仍由原生流程管理，浅副本不跨帧缓存，不释放借用数据，不向源视窗写后再恢复。原有窗口及 Region 生命周期、场景帧推进、相机标记和作业退出机制不更改。

DRW 使用该视窗的排除位过滤物体和实例来源，保留其他类型、局部视图、集合、隐藏、叠加层和选择排除设置。勾选类型不能强制显示其它原因隐藏的物体，也不会把类型开关变为渲染可见性或逐实例筛选。

待验：交互拍屏继承、全关、全开、单项和视窗反向过滤，来源失效拒绝、四分区相机、动画相机切换、中途取消及紧接普通拍屏。确认视窗和其它窗口的过滤位均不变。

# R384 当前视区及拍屏的粒子实例

沿用 2026-12-20-role-visibility.md 和拍屏临时 View3D。主线的 BKE_viewport_hide_particle_instances(view) 负责角色位 9 和预设条件。物体模式再按当前视区所属 Maya 窗口判断。普通离线渲染、没有归属视图的调用、原生布局及编辑模式维持原路径。

blenkernel/intern/object_dupli.cc 中 make_duplis_particle_system 生成单物体或集合成员时均设置 DupliObject.particle_system，原生生成器类型为 OB_DUPLIPARTS。只隐藏同时满足两项的实例。发射器的 transflag 不能代表其所有实例，源物体也可能被普通集合或几何节点复用。保留原有发射器显示、源物体、非粒子实例和原生粒子点线、毛发显示。不开关粒子系统，不修改缓存或模拟。

draw_context.cc 的 foreach_obref_in_scene 在创建临时 Object 和按 InstancesKey 合批之前排除逐个实例，连同依赖图预览的直接实例分支。主视图、选择缓冲、深度及 VIEWPORT_RENDER 共享过滤，沿用 axismeld_maya_view 对拍屏副本按原 Region 确认归属的处理。其它角色、选择限制、隔离规则继续生效。外部渲染器自行遍历依赖图的内容不在这条绘制路径内。

transform_snap_object.cc 的 iter_snap_objects 只过滤 dupli 循环，在整个遍历开始时按 View3D 查找所属主窗口，不根据焦点推测。原始 Base 的几何、原点及其它实例仍按旧规则，投影、最近面、射线和遮挡统一使用过滤后的实例。无新缓存或对整场景的额外扫描。

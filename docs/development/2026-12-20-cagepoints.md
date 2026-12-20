# R509 细分笼顶点

Shift+Q 点遮罩的 Subdivision Mesh Points 进入 Blender 原笼顶点选择。拾取沿用编辑模式的原生 On Cage 映射。细分生成的高层顶点没有可供选择的 BMesh 身份，subdiv_components 的绘制标记也不参与拾取。

- 仅接受已开启视区与编辑显示、On Cage 和正视区级别的单个 Subsurf。兼容 smooth_display 的平滑预览及用户已有相同设置，不认领修改器，不切换预览，不应用细分。原笼加平滑的叠画模式不代替 On Cage。
- 限 Maya 视窗、可见可选的本地单用户网格。排除形态键、无可见面、简化关闭细分、相机过滤、局部隔离、裁剪、关闭叠加层等情形。仅查询原始网格，不构造求值几何或写入选择。
- 从物体模式只允许单选，复用 axismeld.mask_points 的编辑模式切入、选点恢复和撤销。多物体仅接受已经同时编辑且全体符合的会话，一次原生 mesh.select_mode 切换到纯顶点域。任一成员不符合即整组拒绝。保留原生选择同步，不执行清空、切换工具或更改选择约束。
- adapter 在菜单查询和执行时分别调用 cage_points.available(context) 和 run(context)。执行前重取完整上下文，不持有跨事件的对象或编辑网格引用。无需增加注册项。

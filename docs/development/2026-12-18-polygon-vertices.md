# Display → Polygons → Vertices

Maya 2026 的 buildDisplayMenu.mel 和 defaultRunTimeCommands.mel 将 ToggleVertices 转给 initHUDScripts.mel 的 verts 分支，调用 polyOptions -r -activeObjects -dv true。主树法线、硬边色、折痕、面中心和编号已有适配。顶点正文没有选项格，使用 display.vertex_dots 绑定原 RTC，主菜单与热盒共用，不新增菜单项。

[Blender 的网格叠加层](https://github.com/blender/blender/blob/main/source/blender/draw/engines/overlay/overlay_mesh.hh)在点选择域提交编辑网格顶点批次，97910fa376b 也没有独立显示点的 RNA。GitHub 的 [Index-Visualizer](https://github.com/nutti/Index-Visualizer) 是 MIT 编号插件，不能替代原生编辑点的遮挡。只复用 Blender 原生批次、着色器、隔离过滤、裁剪和透显逻辑。不导入外部代码。

范围限当前视窗内的编辑网格，在边、面或边面混合选择时额外显示顶点，作用于该视窗所有编辑网格。含点的选择模式仍按原生规则强制显示点，菜单不可操作。关闭叠加层时不强开。无物体模式顶点、独立大小或按物体保存。兼容界面在编辑网格叠加层面板中也可以切换同一视窗开关。沿用原生视图状态，不写几何、对象、工具选域、偏好或撤销栈。

View3DOverlay.edit_flag 已是 int，旧位至 22，保留弃用位 5、20，新增 23，不改变存储结构和默认位。与已有标记一样跟随视窗布局保存，旧版本不解释新位。缺少新 RNA 时新入口不可用。额外绘制不改变 select_vert_，不进入选择或深度专用通道，边着色与实际命中域保持原样。

集成时更新命令白名单与目录统计。建议实窗在同网格双视区的边模式比较左开右关、再切面和透显，左窗勾选只增点标记，右窗不变。沿同一像素核对边和面点选域，关闭顶点标记后切点模式仍可见，切回边模式不残留。

# Current Pane 着色与照明

基线 67f3e4a300c。仅复用热盒已有行。Shading 的 Wireframe on Shaded、X-Ray、Backface Culling 绑定 display.wire_overlay、display.xray、display.backface_culling。线框叠加要求已打开叠加层且处于着色模式；不强开叠加层。X-Ray 依照原生选项只在实体、线框使用各自的位。背面剔除只在实体模式可用。原始设置操作器及其键位不变。热盒释放时只传命令 ID，因此热盒内共享上述命令的其他行也按当前显示能力复查，防止在失效模式修改后台位。

Lighting 的 Use Default Lighting 和 Use Flat Lighting 仅对应实体模式的 light=STUDIO 和 FLAT，前者沿用用户选定的摄影棚，不重置灯光资源。MATCAP 时均未选。原有 Use All Lights 和 7 维持不变，不能把材质预览关闭场景灯等同默认照明。Shadows 对应实体 show_shadows。space_view3d.py 的 VIEW3D_PT_shading_options 与 workbench_state.cc:173–180 在透显且 alpha 非 1 时不提供阴影。view3d_axismeld_components.cc:77 排除阴影，因此保护当前面独显。三项新固定命令为 view.default_lighting、view.flat_lighting、view.shadows，不生成键位。

写操作只针对发起命令的 3D 视窗。switch03 检查实体模式线框、背面消隐、阴影、平面与默认照明，X 射线显示时拒绝不支持的阴影，切换模式后拒绝不适用的命令。多窗、叠加层关闭、透明度边界、面独显及释放前改变视图留到 L03。

# 位移驱动凹凸着色副本

Maya 2026 scripts/muscle/cMuscle.mel 342–346 调用 cMuscleDisplace.mel 143、486–511。其网络把控制器世界变换与位移数据接入 cMuscleShader，并把文件节点颜色同时接到控制器和着色器。AEcMuscleShaderTemplate.mel 展示图像、位移输入、半径、振幅和混合等属性。

- deform.create_muscle_shader 复用已有 R783 线段、曲线和位移副本。只选一个有真实连接且结构完整的位移副本，原生控制器负责计算，保留修改器和全部原材质。确认框列出控制器，可选当前渲染 UV 上已经载入的本地图像，未指定时仅使用位移。只读图像，不读写外部文件。
- 新建旁置的未变形基底副本，关闭渲染。Geometry Nodes 的 Object Info 使用原始空间，按索引取源的求值坐标，减去副本基底坐标，点乘基底法线得到有符号高度。两边点边面角数量须与创建时相同，否则输出零高度。不得改变双方基底或点序，等量重排不能检测。控制器和振幅变化自动反映在材质中。
- 仅新副本使用独立原生材质。命名浮点属性连接 Attribute → Bump → Principled Normal，可用图像亮度乘高度。材质预览或渲染着色下才显示，恒定高度或未覆盖顶点没有凹凸。没有几何二次位移、Maya 程序投射或图像反向控制变形。删除着色副本可解除引用，无需脚本处理器。
- 复用 muscle_displace._scope(ALL) 的只读筛选与完整确认、_guide_stamp 和来源令牌。创建失败仅回收本次新增数据。注册使用 axismeld.muscle_shader(command=...)，INVOKE_DEFAULT、一次撤销。

# 变换时颜色反馈

Maya commonSelectOptionsPopup.mel 的 Color Feedback 控制软选择显示。这里明确只做变换时反馈。Blender transform_generics.cc 的 calculatePropRatio 已将选择、距离、连通、随机等实际衰减写入 TransData.factor，transform_convert_mesh.cc 将普通编辑网格的 loc 指向该 BMVert 坐标。直接读取非零系数并显示蓝、黄、红的连续色点。移动幅度还可能受约束影响，颜色只表明权重。

每个 SpaceView3D 的运行时标志第 7 位控制 axismeld_soft_colors，默认关闭，不写工程、动画、属性或选择。axismeld_soft_colors_supported() 只读查询能否在当前视图启用，允许先设置再开启比例编辑。关闭时可以略过能力判断。只支持 Maya 主窗口布局、单物体普通编辑网格、实体显示且叠加已开。排除透显、透明材质或物体色、纹理和顶点色显示、置前、线框、裁切、局部视图、组件独显、修改器、镜像及超过 200000 个编辑顶点。独显不保证掩码外权重为零，暂不提供容易误导的部分反馈。

仅在 drawPropCircle 的已有 3D 视区 POST_VIEW 生命周期内插入，drawTransformView 已约束来源区域与叠加层。通过真实活动窗口和编辑物体复核能力，仅接受 T_MODAL、T_PROP_EDIT、TransConvertType_Mesh、移动旋转缩放及单容器。使用 draw_context.cc 的 overlay_fb，该帧缓冲由 draw_view_data.cc 绑定共享深度。深度比较 LESS_EQUAL，禁写深度，不加穿透及深度偏移。原生可变颜色点着色器按有界批量提交，零权重、隐藏或跳过的点不画。无额外回调、常驻缓存、历史或渲染数据，不接管 transform.cc 和临时枢轴。

后续集成关注拖动改半径与随机衰减、近远遮挡、透显和透明切换、前后视窗及独显、确认取消和普通 Blender 布局。使用真实系数比对，不以距离再算权重。未变换时无预览。此批不执行验证。

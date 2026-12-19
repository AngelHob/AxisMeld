# 双面照明和雾的视区数据

Maya 2026 本机 createModelPanelMenu.mel 的着色与照明菜单按 modelEditor 分开保存 fogging、twoSidedLighting。hwFogOptions.mel 提供颜色、密度、范围和衰减方式。Blender 对应基础是 Workbench 的已有背面法线处理、逐片元深度与 EEVEE 的 Mist 距离模型。无需添加插件或雾体资产。

- 仅为每个 SpaceView3D 增加会话设置。放在 View3D_Runtime 现有引导线标志之后，先用对齐空位放三个字节，再放三项标量和线性 RGBA。读取文件及复制视口时由 Blender 的 View3D_Runtime{} 复位，写文件时由现有 shallow_v3d 清空。无新场景、材质、节点和偏好。
- axismeld_two_sided_lighting 对应反向单面标志，默认为双面。关闭保留背面可见，只影响适用的 Workbench Studio 实体不透明表面。背面剔除与双面照明分别控制。忽略渲染、图像导出、非 Maya 与不适用的着色路径。
- axismeld_fog_enabled 默认关。默认线性，起止 0 到 100，密度 0.1，线性颜色 (0.5, 0.5, 0.5, 1)。可选指数和指数平方。片元深度参与计算，透明度决定最大混合量，背景、文字、覆盖层保持。没有插值顶点雾源。
- RNA 隐藏、不存储、不插帧，不引入依赖图修改。沿用当前区域重绘通知。调用方在核对视区后读写，绘制端另按当前上下文判断，退出工作区不会让保存的预览进入渲染。

待功能阶段结束再检查 RNA 默认值、旧文件读入、子窗口状态、编辑实体视图、不同后端和渲染隔离。

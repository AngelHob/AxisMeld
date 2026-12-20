# 网格显示 · 顶点色材质通道

Maya 2026 startup/defaultRunTimeCommands.mel 与 initPolygonsUI.mel 的 polyChangeColorMatChannel 分别对应 none、ambient、ambientDiffuse、diffuse、specular、emission。AxisMeld 保持 2026-12-19-color-preview 的当前视区实体顶点色预览边界。现有 Workbench 工作室光源已提供环境 RGB、四灯漫反射、Blinn 高光及透明和不透明两条照明路径，不引入外部库。

## 接口

沿用隐藏的 SpaceView3D.axismeld_vertex_lighting，使用 View3D_Runtime 原 _pad_joint_size 的一个字节。以往两位不再占用，不扩入相邻的世界镜像位。保持零值原生、1 无光照、2 完整 Studio，不改变旧命令。新项使用 3 环境色乘顶点色，4 环境加直接漫反射，5 顶点色作为工作室高光反射色，6 直接漫反射叠加自发光，7 仅直接漫反射。发光项在阴影及凹凸效果之后、雾之前加当前混合后的顶点色，不会发光照亮别的物体。各通道仍受选用的 Studio 灯组影响，环境色或高光为黑时相应项可以为黑。这里没有 Maya 材质网络模拟。

## 绘制

仅 Maya 布局及键图、交互实体顶点色、物体或网格编辑模式使用新通道。照明在帧副本切为 Studio，SceneState 比较模式变化重置 TAA。利用 WorldData 的空闲整数传通道。沿用原生材质记录的顶点色哨兵和现有材质混合位，仅在 mesh 顶点阶段给顶点色通道加标识。原属性材质金属度为零，片元内可还原。延迟路径以 RGBA16F 材质缓冲 alpha 现有 0–255 编码之外的 256 偏移传标志，透明路径用同一顶点标志。非顶点色回退物体仍用完整 Studio，原生和旧选项照常，不读写场景或材质。无新增 GPU 批次、纹理、管线变体及额外通道遍历。

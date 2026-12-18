# 球谐波多边形原语

Maya 2026 的 defaultRunTimeCommands.mel 第 3604–3615 行把主行和方块转给 performPolySuperShape SphericalHarmonics 0/1。performPolySuperShape.mel 第 31–53、433–440 行和 modelingToolkitPluginInitStrings.mel 第 627 行起给出半径、每象限分段、垂直与水平各两对倍率和指数。[Autodesk polySuperShape](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-EEF70E46-D226-4020-AF9E-44175C5E3838) 将其定义为球面频率调制。文档和 MEL 未给出求值公式。Blender 没有同名建模操作。[GitHub 上的形态生成资料](https://github.com/jasonwebb/morphogenesis-resources) 和 [Google 的球谐库](https://github.com/google/spherical-harmonics) 未提供可直接复用的 Maya 四组参数球网格实现。未引入外部代码。

沿用超椭圆的原生 BMesh 球、世界轴和 3D 游标位置，Z 为极轴。近似模型按经度与纬度各取两个带符号幂波，第一个正弦，第二个相移四分之一周期。倍率 0 关闭该波。半径系数为 1 + 0.2 × cos²(纬度) × 四项之和，限定在 0.2–1.8。两极固定在正负半径处，周向整数频率保证接缝周期，极点保持单顶点。与 Maya 插件顶点值、数学正交球谐展开及照明功能无对应保证。只做闭合实体，不实现螺旋、随机按钮、材质或生成历史。

默认 16 × 16 每象限，采用可见起伏预设，区别于 MEL 初始化零倍率。四个倍率归零恢复球体。倍率限制为整数，正弦 -20 到 20，余弦 0 到 20，指数 0.1 到 5。每象限至少 1 且至多 64，至少为该方向最高倍率的绝对值，单网格上限 32768 面和 32514 点。拒绝欠采样。原有 _build 继续核对数量、面积、法线、流形和体积，通过后才交给 _link。参数弹窗复核来源，沿用 REGISTER 和 UNDO，可在调整上一步操作中改参数。主行与方块共享 axismeld.m3_polygon_extra 的 SPHERICAL_HARMONICS，菜单映射与翻译统一整合。

待验默认轮廓、零倍率、负倍率、低指数、分段上下界和欠采样、单极点、取消及单步撤销、调整上一步操作。当前只做开发。

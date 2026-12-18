# 多边形 Ultra Shape · 双轮廓超公式近似

本机 Maya 2026 的 defaultRunTimeCommands.mel 3618–3629 将正选和选项交给 performPolySuperShape。该脚本 29–69、445–462 设半径 1、每象限 16×16，两方向各有两倍率、两对局部指数、混合和总指数。初始倍率 0、指数 1、混合 0.5。 [Autodesk polySuperShape](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-EEF70E46-D226-4020-AF9E-44175C5E3838) 解释各参数作用，没有给出求值公式。入口与弹窗应说明使用超公式近似，不能承诺 Maya 逐点一致。

Blender 球体提供闭合拓扑，未提供该双轮廓生成器。参考 [公开三维超公式](https://github.com/jasonwebb/morphogenesis-resources#superformula) 及 [MIT Blender 示例](https://github.com/WannesMalfait/Blender-Add-ons)，仅据数学表达式自行实现，不复制或加载插件。每方向将两个 |cos(m·t/4)|^p + |sin(m·t/4)|^q 按混合权重线性组合，取 −1/总指数次幂。组合水平与垂直半径，垂直按极点归一以保持中心到极点距离。水平使用 −π 到 π，垂直使用 −π/2 到 π/2。参数镜像时垂直沿用水平。

基础预设复现两组零倍率得到球形，另给花瓣、棱果、双频预设，切换预设填充后继续调整。只处理闭合单层，倍率取 0–30 整数，指数 0.25–4，每象限至少 2 段且不少于有效倍率。拒绝超出 1/8–8 的轮廓系数、非有限值和退化网格。无螺旋、随机节点、持续生成历史及额外数据层。复用 polygon_extras 的来源锁定、临时 BMesh、面向与体积检查、当前集合、游标、失败回滚与单步撤销。仅增加枚举尾项，旧参数与入口不变。

待统一验收基础球、双频、镜像、极点、调低分段拒绝、取消与撤销。主入口及选项格分别使用 CreatePolygonUltraShape 和 CreatePolygonUltraShapeOptions。

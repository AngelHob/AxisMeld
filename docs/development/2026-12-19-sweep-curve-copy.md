# 创建扫掠圆管（独立曲线副本）

基线 c96201acedf。Maya 2026 startup/defaultRunTimeCommands.mel 3478–3487 定义 CreateSweepMesh / CreateSweepMeshOptions。plug-ins/sweep/scripts/performSweepMesh.mel 238–250 以路径产生扫掠，选项管理多个路径的节点归属。这里明确限定单路径静态副本，仍为可编辑 Curve，既不产生多边形网格，也不保留源连接。未选中时不创建默认路径。

* 现有 curve.bevel_geometry 直接改活动曲线，surface.sweep_profile 需要另一截面物体，stroke_convert 将蜡笔转成网格，均保留。复用现有圆形倒角的 Blender RNA、曲线几何快照和 CV Hardness 的复制发布事务。正文局部半径 0.15、倒角分辨率 3、开口；选项支持调整半径、分辨率和开放路径的端盖。curve_bevel.cc 187、302 在 FULL + ROUND 下每圈 4 + 2 × 分辨率；displist.cc 1638–1676 处理端盖。控制点半径与对象缩放继续参与原生求值，不保证避免自交。
* 限物体模式单个本地单用户静态传统 3D 曲线路径，拒绝共享、隐藏、动画、修改器、形态键、依赖其它截面、奇异变换及采样量超限。确认前复核来源视区、物体、路径、控制点、材质与集合。新对象沿用原件的物体渲染可见性，原件不变，沿用源材料槽，不写材质，成功只选副本，一次撤销，失败清理。
* 顶栏捕获行 maya.common.create.sweep_mesh 与方格 RTC 都为空，按精确行和路径映射。热盒原始捕获缺该条，仅在 Create 的同序位置复用顶栏静态参考行，不另加扩展行。原生圆管的半径及分辨率后续仍可在数据属性修改。
* 实窗候选检查两条入口及取消、来源变化、共享拒绝、独立可编辑结果与真实网格求值。验收阶段再运行。

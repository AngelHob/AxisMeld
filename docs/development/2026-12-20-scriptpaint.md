# 绘制脚本工具中的球体绘制预设

本机 Maya 2026 scripts/startup/defaultRunTimeCommands.mel 将 ScriptPaintTool 和 ScriptPaintToolOptions 交给 others/artUserPaintToolScript.mel 的 4 与 3，后者额外显示设置。artUserPaintProperties.mel 支持工具初始化、获取表面、取值、写值和结束回调。随附 others/spherePaint.mel 明确作为该工具的例子，依据表面采样点的值定位、等比缩放球体，零值移除。这里仅复现这一具体绘制用途。没有 MEL/Python 输入、脚本扫描或动态调用，不提供通用回调。不复制 Maya 代码。

采用 Blender 自带 Weight Paint 与几何节点。沿用 context_colors.weight_target、paint_reduce_weights._enter、paint_return 和 instance_distribution 的节点接口。只接 modify.paint_spheres 与 .options，名称明确为球体绘制预设（副本）。选择一个可写、静态、单场景单用户普通网格，确认后按当前视图右向错开两件新物体。第一件是按源网格面与顶点重建的空白画布，保留原始世界形状，不带源物体的材质、UV 或权重。第二件禁选、随画布移动，读取其局部点及唯一专用顶点组，以正权重驱动 Ico Sphere 实例的选取和大小。两件均不渲染。错开有助于避免在原件上重叠拾取；透视和取景仍由用户控制。必要时框显全部查看预览。真实绘制间隔是原网格顶点分布。权重清零后该点不输出实例，半径是权重 1 时的大小。

限 8192 点与 65536 面角，二十面体细分 1–2。节点中再限制实例点数和细分，保持实例，不实化。选项格允许新建时设半径和细分，进入原生权重绘制后显示现有 Tool 设置。后续在预览物体的几何节点修改器输入调整这两项。退出后选择画布再次调用，同一操作只恢复对应组绘制，复核画布、预览、父级与节点直接引用，不按对象显示名猜测。手工改坏关联或删除预览不再创建嵌套副本。

不改原网格或用户画笔设置。确认前后复核来源、选择、物体、几何和绘制限制。保留归一化、镜像与多组安全规则，拒绝会阻止向空组写入的限制。失败先退出此次绘制再回收新物体、节点组和数据，恢复原选中与活动项。外层单步撤销，回收失败保留撤销。

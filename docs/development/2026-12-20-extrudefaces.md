# 面挤出组合参数

沿用 [挤出选项](2026-12-19-extrude-options.md) 的 mesh.extrude_region.options 与同一确认框。参考 [Maya 2026 Extrude Options](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-0026EDC2-E6F7-4C57-A22F-CA6D440CE4AD.htm)，只在面域的挤出方式末尾增加“面挤出（偏移与分段）”。默认方式、原有两种法线挤出、世界轴挤出和边域均沿用原逻辑，不改热键。没有 Maya 构建历史。

- 一起挤出默认开，沿区域外缘生成侧壁；关闭时按面各自生成。厚度沿面法线，偏移正值向内、负值向外，均为有符号距离。厚度默认 0.1，偏移默认 0，允许只内缩或外扩。两值必须有限且至少一项非零。分段为每条侧壁纵向的段数，默认 1，范围 1–64。
- 保留原单编辑网格、可见开放区域、选择域和拓扑快照。确认时回到原视区，重新获取选区与网格快照，面记录同时包含法线。取消、来源失效、选区改变或参数不合法时不提交。
- 只调用一次 mesh.axismeld_extrude_faces('EXEC_DEFAULT', True, ...)，返回原生状态。确认框不单独登记撤销，由原生操作登记重做及撤销。原生端负责隔离施工、顶盖与连续边界、退化检查和整体提交。将厚度传入 BMesh inset 的 depth，偏移传入 thickness，对输出侧壁的成对纵向边去重后切 divisions - 1 刀。Python 不执行第二遍 BMesh 写入，不创建或删除 UV 层及选择集，也不把失败请求退回旧宏。

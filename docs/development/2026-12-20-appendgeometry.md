# 附加多边形的几何提交

按 [Maya 2026 工具选项](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-64F5F39D-7F71-4608-BBA4-F48E3B985933.htm) 与 [polyAppend](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/polyAppend.html) 处理一个有序面。接续 R412 的笔势，外层负责来源、事件、索引更新和编辑撤销。

- prepare 只读。输入 3–256 个局部角点，首边必须与原有边界面的方向相反，复用的其它边一样。拒绝隐藏及非边界目标、重复面、重复点、退化、折返、投影自交和歧义绕向。以平移缩放后的有向面积法线与首边建立投影基。保持平面时检查共面性，关闭时保留输入深度，仍要求投影简单。仅检查当前轮廓和所用边界，不做全模型碰撞或焊接。
- 原始轮廓由 Blender mathutils.geometry.tessellate_polygon 生成预览三角。划分 1–64 仅等分新边，预览三角使用同一直线上的原端点，避免把共线等分点作为三角耳。最终面总计最多 2048 角。计划只保留数值，不保留 BMesh 引用。
- commit 先按原输入复核计划，复用已有顶点和边，一次 faces.new 创建有序面，只写本次新面材质编号和新面角。NORMALIZE 等比缩放投影至单位框，UNITIZE 三角形为等边，四角及以上沿方形四边分配。NONE 或没有活动 UV 层不写 UV，不增层。失败时按新面、新边、新点顺序清理，仅清理由本次新建且未被使用的元素。异常交外层保留必要的撤销保护。

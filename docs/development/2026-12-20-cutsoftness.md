# R178 多切割与插入循环边的新边平滑角

[Maya 2026 多切割选项](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-B038B745-267E-4EDF-8201-EED826DC6837.htm) 将 Smoothing Angle 放在 Cut/Insert Edge Loop 下，0° 强制硬边，180° 强制软边。AxisMeld 沿用原生 Knife 默认行为，额外设“设置新边软硬”开关，默认关，首次启用的角度为 180°。仅 Maya 键位和界面的内置刀具首击或 Ctrl 插环起步时读取，单次操作期间冻结；切片、投影和普通 Blender 调用不参与。

## 处理范围

普通刀线与 Ctrl 插环通过 knife_make_face_cuts 写回。只在原始 kfe_array 已去除悬边后收集本次创建且 is_cut 的边，跳过原有边、切分得到的边段和补洞辅助连线。每个编辑对象完成切面后再处理一次，限定两侧为两个有效面的新边，列表与法线缓存随本次写回释放。无需全网格标记、扫选区或另建撤销。

BM_face_split_edgenet 会先复制原面法线。中间角度按编辑网格局部坐标用 BM_face_calc_normal 临时求两侧真实几何法线，每个相邻面只算一次。夹角不大于阈值则软，否则硬，退化时保留原判断。端点直接写硬或软。只写边 BM_ELEM_SMOOTH，保留面平滑设置及自定义法线，平面着色时未必显示差异。原提交、撤销、选择与法线更新路径不变。

待集中验收普通切线、Ctrl 插环、原硬边分段、非共面四边形、0°/180°、取消与撤销、切片及原生兼容路径。

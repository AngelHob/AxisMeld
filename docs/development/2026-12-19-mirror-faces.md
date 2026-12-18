# 选面镜像

Maya 2026 的 contextPolyToolsFaceMM.mel 调用 MirrorPolygonGeometry 与 MirrorPolygonGeometryOptions。performPolyMirror.mel 的 polyMirrorFace 有轴、位置、切割、合并等多种选项。本入口仅支持选面复制和可选的同点接缝。对象级 mesh.mirror_geometry 及已有 mesh.symmetrize 保留，不占用同名 RTC。

Blender 的 bmo_mirror_exec 在原坐标零平面按距离焊接，不能直接保证偏移平面的接缝和反绕。这里在编辑器层复用 duplicate 的新旧顶点映射、局部反射矩阵、BM_face_normal_flip 和 weld_verts。输入限定单个本地单用户、全显示、纯面域的网格，拒绝局部视图、形态键、追踪层、自定义法线、多重细分数据。上限 4096 个选中面。主项默认局部 X 最大边界，选项可换轴、最小边界或自定平面，偏移为局部长度。默认不合并。合并只接受精确在平面上的已选开放边及其端点，不按距离吸附其他点。

保守限制整网格在镜像面同侧。拒绝共面选面、退化、穿面或拼接后分叉。未合并时接缝两侧可以共位置，但保持各自顶点。独立 BMBackup 副本内完成数据层核对、原生复制、反绕与接缝处理，再按新半空间识别结果并核对点边面数和流形。失败释放临时副本，成功才提交并选择新增面，单次原生撤销。仅对已有合法网格操作，不修复输入自交或承诺同步修改器求值。

待统一实机验收。半张网格在非零平面焊接，观察法线与接缝；检查相邻选面共边仅复制一次、取消和拒绝时原始选择不变、撤销恢复。

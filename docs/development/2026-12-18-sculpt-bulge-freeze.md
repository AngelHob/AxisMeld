# Mesh Tools → Sculpting Tools 的膨胀与冻结

## 限定入口

本机 Maya 2026 的 defaultRunTimeCommands.mel:10707、10801 分别激活 Bulge 和 Freeze。[Autodesk 雕刻工具说明](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-820F611F-3380-4D33-AC69-EEC62A59109B) 说明前者沿各自顶点法线移动，后者用于保护刷过的顶点。以现有 [原生雕刻笔刷](2026-12-18-native-sculpt-brushes.md) 的激活和核验方式增加两条映射。

- sculpt.bulge 使用 Inflate/Deflate，类型 INFLATE。mesh/brushes/inflate.cc:97–102 收集各顶点法线并应用强度和衰减。保留 Blender 原生反向、压力和轴锁。
- sculpt.freeze 使用 Mask，类型 MASK。mesh/brushes/mask.cc:95–104 写入渐变遮罩，mesh/sculpt.cc:7339 使用其反值控制影响。满值保护，部分权重仍允许按比例变形。沿用当前 Blender 遮罩显示和解除方式，不承诺 Maya 蓝色覆盖及相同热键。

资产相对路径见 blender_default.py:5499、5529，RNA 枚举见 rna_brush.cc:155、177。仅在当前可编辑且可见的雕刻网格上切换内置资产，激活不落笔，不强改用户参数。保留现有 Fill 在 BRUSHES 末位，旧检查遍历后仍可核对它。无需新增菜单项、用户偏好或持久数据。

## 保持禁用

- 本机 LockNormals 和 UnlockNormals 进入 polyNormalPerVertex 的冻结与解冻。mesh_normals.cc:763–770 会把与自动方向相同的法线编码为零。自由角法线虽可存绝对向量，bmesh_mesh_normals.cc:1877–1940 的编辑工具仍可能整层转换。局部锁定和不误删原法线均无法保证。[Stash Normals](https://github.com/pixelbutterfly/stash_vertex_normals) 是快照恢复方式，未采用或引入代码。
- 本机 PolygonBooleanSplitEdges 进入布尔操作。[Maya Mesh 菜单](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-797DD7AE-11D4-4399-8B31-BA0B67D33650.htm) 要求沿相交线给首个网格插边。GEO_mesh_boolean.hh:35–39 仅交、并、差；editmesh_intersect.cc:266–288 会处理参与相交的双方；edge_split 拆开已有边。均不直接对应。
- Smear 要求沿各点原表面切向移动。draw.cc:262–275 的 Nudge 使用同一个笔刷法线，颜色涂抹及多分辨率位移涂抹也不符合。

model19 只激活新增的两种笔刷，检查工具、资源引用、菜单选中态和没有自动落笔。实际笔触与冻结权重留到 L04。

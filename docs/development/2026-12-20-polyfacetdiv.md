# R419　创建多边形的边等分与初始纹理

参考 [Maya Create Polygon Tool Options](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Modeling/files/GUID-437F12DC-669A-43E7-AFAF-D63156AA04F4.htm) 和当前 append_geometry.py 的输出约定。只扩展 MESH_OT_axismeld_create_polygon。两个属性都不沿用上次操作的值，默认一段且无 UV，保留原先单面创建和一次撤销。

- 原有手势、退点、移角和 close_after 只计手绘角点。原始角点最多 512，divisions 为每边 1 到 64 段，最终环最多 2048 角。到达本次容量后允许回退或 Enter 收口，执行路径独立拒绝超额输入。
- 原始轮廓经原有简单多边形检查和放置投影后，在相邻局部三维端点之间等距插点，包含闭合边。曲面投射也只求原始落点，新增点位于两点连线。拒绝非有限或浮点精度下重合的分割点。保留单个 N 边面。
- NONE 不创建层。NORMALIZE 使用原始角点求面积法向与首边基向，按最大投影跨度归一到单位区间，等比例插值各边，无法形成有效平面投影时取消。UNITIZE 与附加到多边形一样，最终三角形用等边三角形，四角及以上按四边分配角点，确保经过单位方框四角。
- 仅在新建的临时 Mesh 上用原生 Corner float2 属性写入 UVMap，设置活动和默认层。逆绕序时按最终 corner_verts 写入，保持各顶点对应的 UV。所有可失败的几何、投影及建层处理都在添加对象前完成，不操作旧网格、材质和专业 UV 工具。

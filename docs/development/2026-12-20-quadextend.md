# R399 四边形绘制 · 拖动延伸

依据 Maya [工具选项](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-35D650EE-C840-4E4B-8E5C-DC5FFE4DA53A.htm)、[延伸边](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-AD1DB294-3E91-4E91-8B8C-993F83634220.htm)、[绘制四边带](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-868805BC-CED5-4262-826E-203EE914B71E.htm)。本模块仅计算与落地几何。与事件层共用一次 Picker 快照，调用 R394 的 QuadSurface 以及原 quad_geometry、quad_picking 的开边、绕序和拾取逻辑，复用来源和 GPL-3.0-or-later 许可见 2026-12-20-quaddraw.md。不修改已有 Poly Build。

- 起点按 UI 缩放后的 12 像素取边。EDGE 延伸一条开放边；LOOP 通过相邻两四边面且价数三的边界点延续，止于角点；BORDER 沿唯一连续边界走整圈。拒绝隐藏、分叉、不连贯绕序和不能确定外侧的投影。直段按鼠标位移，闭合边界按种子边向外分量外扩，角点取两侧偏移直线交点。无 Live 时每个点沿其自身的视平面移动，保留原深度。
- 空白处按外层传入的等距像素折线和末端画带，宽度为左右两侧总间距。无目标沿 R394 的世界网格，有目标均要求首交，缺点不降级，检查边中点和面内采样并拒绝显著深度断裂。离散采样不能证明两次采样间曲面处处连续。暂不从单个顶点起扇形面。
- 复用可见、无隐藏邻接的开放点实现像素容差自动焊接，0 禁用。只复用旧点，禁止移动、合并、删除原有顶点，防止单点粘合成蝴蝶结、同边同向、非流形、重面和折返。预览与提交共用同一计划，预览输出世界坐标；提交只建缺少的点、边和四边面，异常倒序清理新增元素。工具层负责事件间重建、撤销与刷新。

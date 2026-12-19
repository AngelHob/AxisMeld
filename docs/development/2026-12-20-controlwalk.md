# 控制点按参数方向游走

依据 Maya 2026 scripts/others/pickWalk*.mel 中对晶格点的专门分派与 [pickWalk 文档](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/pickWalk.html)。本地参数约定为左/右沿 U 减/增，下/上沿 V 减/增，晶格 IN/OUT 沿 W 增/减。曲线只使用 U，NURBS 曲面允许按有效的 U/V 移动。方向来自控制网，不依屏幕左右或观察角度。

Blender editcurve_select.cc 的 select_next/previous 扩充选区，按扁平序号不能保证留在同一控制行。按原生网格步长 1、U、U×V 规划。活动点索引和晶格隐藏位通过 [R297 原生控制点操作](2026-12-20-controlactive.md) 在编辑器中直接处理，替代早期清空再写 RNA 的方案。外层统一负责按键与撤销。

仅在 Maya 预设实际 3D 视图中，处理可见、可选、单用户且只有一个编辑物体的控制点。多选限同一样条或同一晶格，贝塞尔锚点携带原左右柄选择状态，不接管单独柄。周期仅在对应样条轴首尾相接。任一开放边界、隐藏目的点、整圈平移不变都保留整组选区并结束，不跨行或跳过隐藏点。晶格点读取编辑态的隐藏位，包含在“仅外部”模式下由 Blender 隐藏的内部点。空选、隐藏来源、跨样条、多物体、非适用方向交还原键图。

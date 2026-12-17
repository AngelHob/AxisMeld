# 两个三角面同时退化的 Maya 选择集对照

仅测试 Maya standalone 2026.2。使用与 axismeld_triangle_merge.py 中 k=2 一致的闭合立方体，端点 A=(-1,-1,-1)、B=(-1,-1,1)，两个三角面第三点 D=(-1,1,-1)、E=(1,-1,1)。其他顶点按坐标字典序排在端点后方。两侧独立试验 AD、BD 与 AE、BE，分别建立每侧双边并集和两侧四边并集。另保留两个端点单独与并集、公共边、两张退化面及其并集、远端面和剩余相邻面。共 16 个快速选择集。

交换 A、B 原始点编号并同步重映射面环，保持位置相同。交换显式输入先后，另行倒置面数组次序以改变原始边号而不改变绕向。共 8 个场景。遵循 axismeld_maya_winner.py 的中心合并路径，先移动两点到指定中点，再调用 polyMergeVertex 距离 0.000001，保留构造历史。每个场景另存 ma 与 mb，分别用独立进程重开，共 16 个工程。原生 objectSet 的查询、实际回选、编号、边界坐标和拓扑都保留。三阶段严格比较，不依赖现有工程、插件或用户配置。

执行 python -B tests/python/axismeld_maya_triangle.py --mayapy "C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe" --output <新目录>。可用 --fixtures 指定 axismeld_monitor_runner.py、axismeld_maya_merge.py、axismeld_maya_winner.py 所在目录。使用 Windows 私有桌面、禁用自动插件与用户脚本、独立配置和项目。只在输出目录创建文件。

result.json 的 passed 表示夹具完整运行且重开严格一致。aligned 单列较小编号胜点及两侧对应边继承是否与预期全部相符，不能将相反结果当作方向验证成功。每个阶段对应 observations.json 汇总 pointWinner、edgeWinners、edgeIds、pointIds、双边与四边并集、退化面和远端面。原始证据为 seed 下各场景的 before 与 after 数据及 ma、mb 下对应 after 数据。若失败按事件日志和留存数据定位，不隐去失败样例。

## 整合结果

`maya-triangle01` 记录八种双三角变体和每种的 .ma、.mb 文件。全部 16 份文件重开与初始记录一致，passed、aligned 均为真。具体口径见[拓扑验收](../compatibility/2026-12-17-relations-topology-results.md)。

# M90 独显索引的材质与松散几何验收

现有双窗测试覆盖前后层、规则四边面、热缓存和选择闭包。draw_axismeld_isolate.cc 现在按原始面首角计算 looptris 段，并按材质槽组装索引。普通视窗批次的复用同时要求所有面、边、点都在范围内。增加以下两项黑盒检查。

1. materials 在同一编辑网格放两行三列不相连的三角形、四边形、凹 L 形面。按列交错排序，左窗只保留 1、3、5 号面，前面分别跳过不同长度的三角形段。四槽中有共享槽、空结果槽，保留面用红绿蓝三色且不按槽序排列。使用实体、平光、材质色，在取消选择后截图，检查各原始三角形重心、凹口空白与右窗原色。后续真实鼠标点击核对原始面序号和不可见区域。
2. loose 同一网格只选全部面，另有远离面的独立边及孤点。独显期间切换到边、点模式，用无选择截图检查右窗和退出后的线点确实可见，左窗同处为空。按投影距离预检吸附半径。在左窗点正常边点，再于左、右、左依次点击松散元素，核对原始边点序号、选择清除和会话不串窗。

复用 axismeld_panel_isolate_window 的同尺寸双视窗、投影、状态和等待，并使用 axismeld_test_environment 和 axismeld_monitor_runner 私有桌面。使用 Ctrl+1 进入和退出，保持原网格不隐藏，检查两窗投影和后端。每个案例保留 PNG、状态、像素及退出证据。测试不声称直接观测了 GPU 调用次数。

在集成目录用 Python 调用 tests/python/axismeld_isolate_materials.py，传 --blender、--output、--gpu-backend opengl 或 vulkan。独立候选另传 --fixtures 和 --helpers 指到主仓 tests/python。可选 --case materials、loose 或 both。每次使用新目录，两个后端串行运行。

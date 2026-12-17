# M86 · 组件隔离后的一刀实窗验收

依据 M83 对交互刀具的范围约束。复用 M42 同尺寸双窗和原生 Ctrl+1、axismeld_component_knife_events.py 的 Maya Ctrl+Shift+X 激活与 Q 交接。只通过事件切割。M42 的后面位于 z=0，x 从 -3.15 到 -1.05，y 从 -0.8 到 0.8。仅准备夹具时调整独立前面为 z=0.65，x 从 -2.75 到 -1.45，y 从 -1.05 到 1.05。前后两块投影交叉，互不共边。侧面作为不相交的对照。后面 0 保持选中，左窗 Ctrl+1 后只允许面 0，右窗保持普通状态，BMesh 隐藏标志不变。

- normal 纵切 x=-1.84，两个端点和整条线都在前面投影内。落点是后面的上下边，正确结果只在后面新增两点、一条内部线、两个子面。若旧 BVH 吸附到前面内部，可能连一次有效分面也没有。
- through 横切 y=0.23，两个落点是外露的后面左右边，线段穿过前面。在首次落点后验证 Knife Tool Modal Map 中 C 的角色，实发一次 C 切换穿透。仅后面允许拆分。另用 through --control 按同一手势、同一几何跳过 Ctrl+1，预期两层都拆分，校验穿透手势真实有效。单独的隔离结果不证明 C 已生效。
- 采用原始几何加精确切线构造预期点、无向边及有向面环；非端点位置按投影像素舍入给出容差。右侧视窗是同一数据的普通视图，不要求它看不见最终编辑。确认前不允许修改几何和隐藏标志。结果记录原生可见面号、工具 ID、模态操作器、像素落点、快捷键、实际网格和差集，保留关键窗口截图。按初始化、隔离状态、刀具驱动、预览、提交后几何区分故障。二进制 SHA 只定位运行件，不能单凭哈希断言已编入某个源文件。
- 本项不验证预览标记像素、撤销、角度锁定、动态改会话、邻面拓扑或 Knife Project。每次仅运行一个独立私有桌面，使用新目录。仅子进程设置组件开关。

```powershell
$t = 'D:/source/AxisMeld-phase0/tests/python'
$b = 'D:/source/AxisMeld-build/isolate-knife-events-20261218'
$s = "$b/stage/tests/python/axismeld_isolate_knife_events.py"
python -B -I -X utf8 $s --blender $exe --fixtures $t --helpers $t --case normal --output "$b/normal01"
python -B -I -X utf8 $s --blender $exe --fixtures $t --helpers $t --case through --control --output "$b/control01"
python -B -I -X utf8 $s --blender $exe --fixtures $t --helpers $t --case through --output "$b/through01"
```

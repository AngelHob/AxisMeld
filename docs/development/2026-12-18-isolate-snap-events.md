# M89 · 同一 BMesh 的隔离和普通视窗吸附

M87 过滤原生编辑网格吸附的 BVH。本项只验证交互输入与目标坐标。复用 M42 的等尺寸正交双窗、编辑网格及艺术家属性。后面 z=0 的矩形完全位于前面 z=0.65 的投影内部，顶点和边中点投影相距超过吸附半径。第三块源面置于 z=0.32，可区分无吸附的平面移动、命中后面及误吸到前面。

1. 选后面及源面，在左窗发 Maya Ctrl+1，确认面号 0、2，右窗无局部视图。清掉原选区，仅选源面左下点。设置自身吸附、单一目标类型与中心吸附源。禁用其他非编辑物体、比例编辑、自动合并。脚本不修改任何用户配置。
2. 复用 axismeld_temporary_snap_events.py 的隔离临时 F20 触发真实 transform.translate，发送鼠标移动并在模态中读取源点坐标，截图后按 Esc 核对原状。操作坐标由两个 WINDOW 各自投影，比较点和边中点的 XYZ、面的投影 XY 与深度。每步重新启动变换，不能据此证明同一个 SnapObjectContext 的缓存复用。
3. face 在同一投影左、右、左命中后、前、后，再对照前面独有条带，左侧应只在源深度平移，右侧命中前面。vertex 和 midpoint 分别对照后层角点及上边中点、前层对应位置，再回左侧验证前层独有位置不会吸附。每次确认源点确实移动、其余几何及原选择、属性、隐藏和范围不变。对照失败时不得仅凭左窗返回后层就通过。
4. 未测最近面、变换确认后落盘、吸附图标与工具手柄。事件都在独立私有桌面子进程，使用新目录。记录二进制哈希、逐步工具状态、目标、容差、实际 XYZ、失配和截图。几何偏差继续跑完后续对照，无法进入或退出模态时停止。

```powershell
$t = 'D:/source/AxisMeld-phase0/tests/python'
$b = 'D:/source/AxisMeld-build/isolate-snap-events-20261218'
python -B -I -X utf8 "$b/stage/tests/python/axismeld_isolate_snap_events.py" --blender $exe --fixtures $t --helpers $t --case all --output "$b/run01"
```

--case 也可选 face、vertex 或 midpoint 只运行一组，不必重跑全部。

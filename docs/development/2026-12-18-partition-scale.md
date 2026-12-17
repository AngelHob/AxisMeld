# M107 · 一次松散块分离的成本与保存后读取

现有 M94、M97–M100 侧重归属、属性、共享和历史。本项只观察单网格向多件分配的实际成本。默认 64 块，可指定 2–512 块。每块一个互不接触的四边面，最大共 2048 点。后台单线程、私有桌面、空配置、离线、禁自动执行，每个目录只运行一次分离。

- ArtistFace 为原始岛号，按四个顶点坐标、绕向和独立边端点核对。普通快速集 All 收全部面，Stripe 收 i % 3 == 1 的面，Sill 收每片下边。另建同名 All 面书签收全部面，确保相同名称在两份目录中仍有独立身份。选区仅用于建组。
- 单次 mesh.separate(type='LOOSE') 从调用到返回计时，含原生操作器内的集合处理，不含切模式、依赖图刷新、验收或文件 IO。另计建组、离开编辑、保存、打开、多物体进入编辑、验收，记录进程总耗时，不能由此推算纯 C++ 耗时。普通脚本只记录当前运行件成本，不为取基线重复启动宿主。
- 分离后和重开后各遍历一次实际几何与原始目录。核对每组原令牌、域、名称、0/1 槽、一个原角色及其余互异 copy、storage 与实际层所有权。按唯一物理层计算标量载荷（FLOAT_VECTOR 12 字节，INT 4 字节），单列目录 UTF-8 和文件字节。排除分配器、字典和宿主结构开销，不当作进程峰值。两阶段比较逐岛目录与物理值摘要。
- 重开后全体一次进入编辑模式，独立测 quick.menu_rows、face_bookmarks.rows 和 view_isolation.menu_entries 各首次与三次后续调用，均要求聚合而无重复。每组只做一次真实 members，计时结束后再将实际返回索引还原为 ArtistFace 或对应边端点并逐项比对。避免每个对象反复切模式或全场景扫描。结果不设跨硬件固定时间门槛。保留 timings、每步日志及 SHA-256。

```powershell
$b = 'D:/source/AxisMeld-build/partition-scale-20261218'
$t = 'D:/source/AxisMeld-phase0/tests/python'
$s = "$b/stage/tests/python/axismeld_partition_scale.py"
python -I -B -X utf8 $s --blender $exe --fixtures $t --pieces 64 --output "$b/size64-01"
# 如需扩大规模，另执行一次
python -I -B -X utf8 $s --blender $exe --fixtures $t --pieces 512 --output "$b/size512-01"
```

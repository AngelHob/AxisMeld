# M66 · 面书签跨编辑生命周期

M42 已验证同尺寸正交实心双视窗、Ctrl+1、左/右交替点选与框选、控制物体和像素覆盖。M60 已验证按独显范围保存、修改、删除、空选回选、旧令牌和共享网格拒绝、独立进程重开。本例只在已有面书签成功回选后观察编辑映射失效和恢复：不做创建菜单、修改组、重开、框选或交换。

## 判定依据

view3d_axismeld_components.cc 的 topology_stamp 观察真实遍历顺序、点边面及环关系、隐藏位，不观察选择和顶点坐标。visible_mask 与 drawing_mask 在编辑映射、活动对象或拓扑不符后令当前范围失效。view3d_buttons.cc 中对象 Local View 的会话号仍可能非零，不能据此判定面域有效。失效后左窗允许保留只含 Panel 的原生局部视图或退出局部视图。所有非隐藏面必须按原始遮挡显示，右窗始终保持普通视图。撤销后不凭编号或相同面数重新使用已经失效的掩码。合法的原书签应能显式重新载入。

## 增量场景

共用 M42 的双窗和三块不相连的面。用原生编辑隐藏侧面 2，再把后面 0 建成面书签。各失效场景从选择 0 开始，最后一次显式恢复从选择 1 开始，以便命中 0 时能证明发生了选区变化。以真实操作器恢复左窗，右窗不激活。对比选择、历史、隐藏、物体、用户属性和原目录。操作后先等视窗完成绘制并截图，再读取掩码，避免把一次 RNA 查询的主动失效当成已完成绘制的证据。

- mode 在左窗隔离后退出编辑，在右窗将 Control 切到编辑并退出，随后回原物体编辑。临时范围和勾选必须清空。确认原有编辑隐藏不变，左窗重叠处应点中前面 1。
- winding 以 mesh.flip_normals 仅反转原后面的有向环，确认点、边、面数量及坐标未变。必须回退。实际 Ctrl+Z 还原原环，不能复活旧范围。读取真实成员并点选前面。
- hide 以 mesh.hide 再隐藏作为书签成员的面 0。已隐藏的侧面保持隐藏，回选此时必须拒绝且不得更改任何状态。Ctrl+Z 恢复仅侧面隐藏，验证当前视窗完整遮挡与真实点选。最后主动重新回选并检查后面可拾取。

每次只启动一个 Windows 隔离桌面窗口，离线禁自动脚本，启用 AXISMELD_TEST_ISOLATE_COMPONENTS。脚本默认在同一窗口依次验证，支持 --case mode、winding、hide 分开诊断。保留 PNG、逐步状态、像素对照和程序日志。脚本仅用真实输入做撤销和拾取，几何编辑走带撤销的原生操作器。未覆盖修改器、透显、拆分重建、库链接和窗口销毁。

```powershell
$b = 'D:/source/AxisMeld-build'
$t = "$b/face-bookmark-lifecycle-20261218/stage/tests/python/axismeld_face_bookmark_lifecycle.py"
python -B -X utf8 $t --blender $exe --output "$b/face-bookmark-lifecycle-20261218/run01" --fixtures D:/source/AxisMeld-phase0/tests/python --helpers "$b/component-integration-20261218/stage/tests/python"
```

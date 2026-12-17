# M98 · 编辑模式分离的窗口历史

M94 第二项的后台夹具已覆盖分离三种入口和保存重开。本项使用 axismeld_separate_groups.py 的两岛坐标、名称和成员对照，在私有桌面的实际 3D 视窗中仅测按选中分离的撤销历史。禁用自动脚本与联网，启用隔离配置的全局撤销。无组件隔离开关，不复测 Ctrl+1。

1. 两个四边面 ArtistFace 为 101 和 202，均有独立逐角 UV 与活动 FLOAT_VECTOR 角层。快速集与面书签分别建立同名 A、B、Both 六条记录。以选中 202 的状态入栈。
2. 调用 mesh.separate('EXEC_DEFAULT', True, type='SELECTED')，一次撤销应完整恢复初始记录，一次重做重新得到相同分配。再次撤销，在原网格改选 101，不推额外选择步骤，按同一操作分离，要求失去旧重做分支。再撤销、重做验证新分支。
3. 每步从场景重新取得对象。编辑网格读当前 BMesh，非编辑网格仅转换成独立临时 BMesh。核对实际面编号、坐标、绕向、每角 UV 和用户向量，原件与新件的活动层名称。对两个目录分别检查旧令牌、组名、原槽号和组大小、原身份及新增副本身份、物理层以及逐条解析出的面归属。撤销和重做前后比对目录原文和物理层数值。原件按固定名称识别，新件只按实际归属判断。对象选中状态、活动对象和选中组件仅记录，不作为分离后默认行为的通过条件。检查期间不切模式，不保留跨撤销 RNA 或 BMesh 引用。
4. states.jsonl 按步骤保留诊断。失败可继续时记录所有历史分支，最后汇总差异。若分离或栈操作自身失败则停止。只做离线代码检查，真实窗口由集成侧串行执行。

```powershell
$b = 'D:/source/AxisMeld-build/partition-history-20261218'
python -B -I -X utf8 "$b/stage/tests/python/axismeld_partition_history.py" --blender $exe --fixtures D:/source/AxisMeld-phase0/tests/python --output "$b/run01"
```

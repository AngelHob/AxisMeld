# M100 · 共享网格分离时的目录归属

component-partition.md 要求按真实来源与去向分配目录。editmesh_tools.cc 对每个处于编辑的 Mesh 只调用一次 Partition，duplicate_identity._components 却把目录和 copy 写在各个 Object 上。只检查编辑代表会漏掉未选中的用户。component_sets._membership_size 会对同一组的重复槽和重复出现身份拒绝读取，面书签尤其可能在单独编辑时也失效。另一个风险是误以令牌为共享依据，跨到拥有独立几何的副本删除有效成员。

## 场景与判据

复用 M94 的 ArtistFace 两岛及同名快速集、面书签 A、B、Both。先用真实关联复制创建空目录 Alias，再在 Source 建六个组。随后对 Source 先做普通复制 Independent、再做关联复制 Linked。实际确认独立网格、共享指针和编辑前每条出现身份。选一个代表编辑分离 202，原网格留 101。两个目录各自按下表核对。

|对象|几何|A|B|Both|出现身份|
|---|---|---|---|---|---|
|Source|101|101|无|101|保留无 copy 的原角色|
|Linked|101|101|无|101|各自保留既有 copy|
|Alias|101|无|无|无|目录始终空|
|Independent|101、202|101|202|101、202|目录原文和物理追踪值保持|
|新件|202|无|202|202|B 随整组迁移沿用原角色，Both 分支另发新 copy|

物理槽位始终 0/1。Source 和 Linked 的 B 同时消失，原网格只分出一个新件，故只保留一条原角色 B。Independent 的 B 是另一份物理数据，不能转给新件。以 Linked 为编辑代表也应得到相同分配。只验证上述明确同源关系，若不同用户有独立绑定、同令牌物理证据冲突、只读或不能验证的历史记录，应明确保护，不能仅凭位置、名称、数据用户数拼接旧身份。建议按真实网格枚举全部目录持有者、先核实原始槽与成员和写入资格，统一构造及发布，最后按所有引用清理；空目录别名不参与赋权。

每个物体单独进入编辑模式，核对真实 members、名称、令牌、槽位、出现身份、追踪层与几何。组合读取时每张网格只取一个代表，并核对 202 在新件、独立件并存。不同角色共用物理层时按 Mesh 汇总引用。保存至独立文件，在同一后台进程禁自动执行重开后重取所有对象，比较两次结果。目录只读检查不能更新身份。未测外部库、异场景写入或撤销。

```powershell
$b = 'D:/source/AxisMeld-build/partition-shared-20261218'
$t = 'D:/source/AxisMeld-phase0/tests/python'
foreach ($owner in 'source','linked','alias') {
    python -I -B -X utf8 "$b/stage/tests/python/axismeld_partition_shared.py" --blender $exe --fixtures $t --output "$b/$owner-01" --owner $owner
}
```

另加 --owner alias 专门检验无目录代表。editmesh_axismeld_partition.cc:109–129 若只以编辑代表字段决定是否准备分离，将直接跳过同网格的有效持有者。仍按真实分离的 202 承接记录，Alias 自身始终为空。这里不是从 Alias 的名字推断来源。

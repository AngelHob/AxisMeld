# M6 同一 Editable Poly 的顶点、场景命名选择集与组件集一起回写

## 选择这一项的依据

axismeld_max_component_write.py 只改变三个组件集，已通过样本的 patch.json 记录 0 个物体、0 个场景组、3 个组件组。axismeld_max_component_bridge.py 只移动物体，axismeld_max_named_roundtrip.py 组合物体与场景组，axismeld_max_component_binding_test.py 只验证组的本地计划。它们都没有把改动后的实际网格交给原生的同名两层集合写入。

max_direct.run 在取原始组件快照后依次更新网格、场景选择集、组件集。max_subobject_edits.apply 再次检查原生组件成员和预选，允许此时场景组已经改变。原生 setVert 和 update 可能影响选区，若不同步骤各自恢复了较早的状态，还可能覆盖上一项写入。尚无已证实缺陷，不预先改程序。

## 单次增量验收

- 只接受同批 raw 探针、write 的未改动 bridge/local.blend 与 audit/result.json。校验操作者给定的审计摘要及文件链。沿用原环境里的原件绑定路径，不能迁移工程后重指向其他文件。换机器应以同脚本当地生成的合成基线为准。
- 一个全新私有 AxisMeld 进程打开该 .blend。第一 Twin 第 7 点 X 从 9 变为 10 个原生单位，点位仍在原三角形平面内。场景 ProbeSet 从第二物体改到第一物体，第一物体 POINT ProbeSet 换成仅第 7 点。两项成员均走实际 UPDATE。只写一个新副本，三个计数各为 1。禁止修改输入工程。
- 一个独立 Max 2026 只打开该副本的临时拷贝。以旧原生实测为对照，按原句柄验证六组的实际激活、场景成员、两个网格所有点坐标、边编号、面环、节点和物体矩阵、预选及隐藏。点坐标按系统单位换算容差。同名物体互不替代。仅改一个顶点和两组成员，其余均不变。此项不测拓扑变化、新建、位移或共享实例。
- --check-only 仅核对旧证据，--audit-only 可指定前次完成写入的输出目录并换新 --output，仅重跑独立审计。测试不从样本目录导入代码。

```powershell
python -I -B tests/python/axismeld_max_mixed_roundtrip.py --blender $exe --seed $raw --write "$w/write01" --audit "$w/audit01" --audit-sha256 $digest --output "$w/mixed01"
```


## 实测

`max-component-sync-20261218/work/mixed01` 从 `write01` 原始导入的中间 .blend 开始。一次 PATCH 回执为 patched=1、quick_sets=1、max_component_sets=1，没有警告。独立 3ds Max 2026 重新打开副本，点位、场景选择集和点组符合预期，其他五个组件组、矩阵、预选和隐藏未改变。输出副本 SHA-256 为 `750cfba02683f97ed671039fcf855640f42b2a7e563b4ad041182951ea00a75d`。

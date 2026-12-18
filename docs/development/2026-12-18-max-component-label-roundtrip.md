# 长中文组件集名的同域冲突回写

只接受 axismeld_max_subobject_probe.py 的原生可见双 Twin 样本及从同一批生成、在独立 Max 中成功重开的 axismeld_max_subobject_unicode.py 样本。两组面名称的前 84 个字均为“组”，末字为甲或乙。原始第一物体的三个面组按 Max 一基成员区分为 ProbeSet 的 [1,3]、甲的 [1]、乙的 [3]。导入时显示名称可能因长度限制截断，与原生名称分开验收。

1. 核验两批回执、原件摘要、辅助探针版本与原生重开实测成员。原始六组、两组长名、同名整物体组均为真值。仅在新目录里处理副本，禁止从样本目录载入可执行代码。
2. 独立私有 AxisMeld 后台导入 labels.max 副本。按所属句柄、域与实际回选成员确定各 token，检查别名唯一，记录后另存 local.blend。独立进程重开核验同一 token 和名称，仅用 UPDATE 将甲换为原生面 2。重新回选八组并核对物体组、网格与矩阵。回写另一份 .max 时应更新 1 个组件集、0 个物体。
3. 第三个私有进程用原生 Max 2026 打开回写副本，以相同 SDK 探针逐域清空预选，再激活每个完整名称，检查甲为 [2]、乙为 [3]，原六组和物体组不变。对照直接来自原生回执，不依赖 UI 显示名称或产品回读。探针代码不写回磁盘。
4. 使用 --check-only 只查原始材料。--audit-only 指向已完成前两步的目录时，只重跑原生复核，仍要求新的 --output。每个阶段留存独立回执。辅助模块取自可信 tests/python，--helpers 默认与 --fixtures 一致。此样本不验证跨对象同名改名或新建组。

```powershell
$t = 'tests/python'
$src = (Get-FileHash "$labels/labels.max" -Algorithm SHA256).Hash
python -I -B "$t/axismeld_max_component_label_roundtrip.py" --blender $exe --seed $raw --labels $labels --source-sha256 $src --output "$work/labels-roundtrip"
```


## 2026-12-18 实测结果

`max-component-sync-20261218/work/label-roundtrip01/result.json` 通过。两组面集合名称长 85 字，前 84 字相同，末尾分别为甲、乙。用 AxisMeld 导入、保存并重开独立工程，仅将甲组从原生面 1 改为面 2，回写副本后由独立 Max 2026 进程读取，乙组仍为面 3，原有 ProbeSet 和另一对象的集合均保持原样。输入 SHA-256 为 `9bf38f8c63f190d30a620517d55edfad20b41b51c6cee725660c620f83dfad82`，输出为 `50a052b5cbe0b718775ad35c93e00d7f8bd81f4b3639bb24d4ee2a44a5625130`。

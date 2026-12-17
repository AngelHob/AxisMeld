# M67 · 面书签跨场景名称和组来源校验

基线为 component-integration-20261218/stage，缺失模块从原仓只读。component_sets.py 原 SHA256 为 43F7883371D4C177BE83FED6FC35CE11837857D3F138B9ECAF65D496D0C91F32，face_bookmarks.py 为 9A1E47321313E8C905100AD805C8F4EB649AD52F556FD8F749CB868F1DC75616。

## 已复现

1. 主场景有 A、B，第二场景仅共享 B。A 的面书签 Panel 与第二场景的物体书签 Panel 合法共存。选中 B 的面后调用 ADD 或 UPDATE，两次分别将 A+B、B 送到 _commit，书签进入第二场景且与现有名称冲突。已有 CREATE、RENAME 校验不覆盖这条路径。M50 对重复名称的导出会跳过。
2. 同一个面书签的原件和带合法 copy 的副本各持不同 origin。menu_entries 返回禁用项，直接 RENAME 仍同时改写了两者。原 _membership_size 只比名称、槽、域和 copy。DELETE 也可绕过 _commit 内仅在有新成员时执行的来源核验。保留组 origin 的副本应可正常使用。

## 修复及边界

- 面书签 ADD、UPDATE 以最终成员为准，在发布前只检查新出现该组的场景。先从旧组所有者确定已存在的场景，再检查新增成员的其他场景。沿用物体/面名称检查和相同的目录损坏拒绝。在已存在的场景，组名不变，令牌确定原组，已有冲突没有扩大。原 _edit 仍阻止同一物体内重名。旧同名需可按令牌修正，不阻止原地更新、移除、删除和改名。忽略未选物体及同名快速集。
- 面书签在全局成员校验时核对 origin，缺失和有值也不等价。来源不一致时报 BROKEN，禁止部分读取或修改，和目录菜单保持一致。旧 AMCS1 的快速读取、断开和补救逻辑保持原样。
- 跳过已验收的常规双目录复制、宿主撤销和保存。用 Python 替身模拟 BMesh，执行真实目录读写、选面、合并和改名；在提交边界检查跨场景拒绝、未写入、跨角色同名、已在场景重名修复、来源冲突与副本正例。无新字段、无主动清理，不修改用户工程。

## 验证记录

在此 stage 下执行

~~~powershell
python -B -I -X utf8 tests/python/axismeld_face_bookmark_integrity_test.py --repo D:/source/AxisMeld-phase0 --integration D:/source/AxisMeld-build/component-integration-20261218/stage
~~~

7 项通过。新增物体书签同名、链接面组同名、损坏目录均在提交前拦截。已在场景内的旧同名仍按令牌可修，其他场景的未选中物体和同名快速集未受影响。来源不同或其中一份缺失时，五种修改和成员查询均被拒绝，匹配时改名保留组来源和副本标识。仅模拟 BMesh、解析和提交边界，未启动宿主，未验证实际撤销和保存。

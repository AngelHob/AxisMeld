# 快速选择集的增量维护 · 2026-12-17

Maya 2026 的 others/relationshipEditor.mel 在 3079–3136 和 3184–3222 行分别读取目标集与活动选择，按目标添加、移除。AxisMeld 沿用目标令牌和来源视口，保留“更新”的整组替换语义。普通 Blender Collection、独立显示、材质、姿态骨骼集均不参与对象增量写入。

## 公共约定

set_management.combine(previous, selected, action) 接受两份可迭代的可哈希成员。按首次出现顺序去重。ADD 保留旧顺序，将新成员依次追加。REMOVE 只删除命中项，幸存项顺序不变。返回元组。输入或结果为空时由上层按整组判断，允许组件模式下某个域或对象清空。

## 对象提供者

- quick_sets.members(scene, token) 按成员序号返回完整对象元组。候选包含隐藏、锁定选择及独立显示以外的场景对象。先查重复标记，再对照会话身份和存档状态。歧义报 AMBIGUOUS，缺项、待更新或同标记副本替换报 INCOMPLETE。相同对象占据多个位置时不能静默去重。失效令牌仍报 MISSING。
- ADD、REMOVE 不调用选择操作。新增项采用来源视窗现有的活动对象优先顺序，保留原组首项。空选择报 EMPTY，结果为空报 LAST，不删除组。重复添加或移除非成员直接返回原令牌，不重写目录和成员标记。
- 仅有实际变化时按既有 UPDATE 提交。核对本地可写、共享场景引用和成员标签，使用新令牌，写入失败按原顺序的逆序回滚。显式 UPDATE 仍能修复无法解析的旧记录。普通选择继续允许部分可用成员，管理视图查询完整成员时不以可见子集代替。
- 保留对象目录 v1/v2 读取与 v2 写入。接口接收由当前视口筛选的选择，关系编辑器只用令牌调用查询，不能按显示名称匹配或直接写入标签。

## 验证入口

~~~powershell
python -I -B -X utf8 tests/python/axismeld_set_management_test.py
python -I -B -X utf8 tests/python/axismeld_quick_sets_test.py
python -I -B -X utf8 tests/python/axismeld_view_isolation_test.py
~~~

纯 Python 检查保序并差、成员完整性、无变化不写、共享场景保护和失败回滚。窗口、撤销重做和重开需另行核验。

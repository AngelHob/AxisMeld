# 拒绝跨页时不得遗留额外布局

efdf16070d8 中 workspace_edit.cc 在多切割保护前调用 workspace_change_get_new_layout。workspace_layout_edit.cc 在目标所有布局均由其他窗口使用时，以来源布局创建副本。workspace.cc 的 BKE_workspace_layout_add_from_layout 将新屏幕加入 Main 和目标工作区，workspace_blend_write 写入布局列表。拒绝路径应保留原工作区、屏幕集合、活动刀具和历史；新建屏幕即使未激活也不能留下。

## 单进程实窗对照

1. 在私有桌面用一个窗口复制当前工作区，在原生第二主窗创建前即确定两个独立工作区。将第二窗口从源工作区切到既有目标。确认目标只有一个 screen，且确实由另一无父窗口使用。窗口 A 不切换到目标作预热，不删除屏幕，不设置伪造占用字段。布局和历史在异步创建结束后再采样。
2. A 编辑四边形，真实 Ctrl+1、Ctrl+Shift+X、三点刀线、Ctrl+D，记录两窗口及每个工作区的屏幕 UID、全局屏幕集合、会话、网格、撤销栈。经菜单使用的 choose_workspace 向唯一已占用布局申请切换，等待超过工作区恢复重试周期。必须实际出现拒绝警告，源窗口刀线、范围和目标窗口均保留。若原刀具或区域变化则停止输入。
3. 确认 Q 可在 A 落刀且副本未切。切页请求前后比较完整布局集合、步骤与活动索引，不假定建窗、切页或初始化步骤数量。记录 result.json、layouts.jsonl、history.jsonl、states.jsonl、events.log。只在唯一增量是目标工作区新增全局屏幕时标识 reproduced。任何布局差异均返回非零，不将预期故障算通过。无持久化文件操作，不直接证明重开行为。

```powershell
python -B -I -X utf8 "$repo/tests/python/axismeld_knife_occupied_layout.py" --blender $exe --fixtures "$repo/tests/python" --output "$work/occupied-layout01"
```

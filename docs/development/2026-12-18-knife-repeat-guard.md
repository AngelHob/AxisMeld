# 多切割期间另一主窗的调整与重复入口

## 入口与最小保护

efdf16070d8 的 modeling_common.py:309–314 明确 Maya 键位 F9 用于顶点模式。这里的调整入口来自编辑菜单，menubar_catalog.py:159–160 和 menubar_native.py:33–35 对应 screen.redo_last、screen.repeat_last、screen.repeat_history。脚本额外记录实际活动 F9 和 G 键表项，不能据此推断用户按了 F9。

- screen_ops.cc:5774–5781、5892–5914 的三个操作共用 repeat_history_poll，只要求屏幕活动及全局操作列表非空。wm_operators.cc:1914–1934 的参数弹窗仅要求上个操作有 REGISTER 标志且原操作自身可用。mesh.subdivide 在 editmesh_tools.cc:171–191 可执行、有 REGISTER 和 UNDO 标志、可调 number_cuts；其前已有锚点，BKE_undosys_stack_has_undo(name) 能找到带前驱的同名步。
- wm_operators.cc:1290–1297、1458–1461 与 interface_region_hud.cc:176 的按钮是否可用取决于 ED_undo_is_valid 和后台作业。已打开的弹窗及 HUD 直接经 wm_operators.cc:1400–1406 或 interface_template_operator_property.cc:312 进入 ed_undo.cc:927–965 的 ED_undo_operator_repeat，在 ED_undo_pop_op 前不经过 ed.undo_redo.poll。参数重做可能替换另一主窗的编辑网格。另两个重复操作走直接重复路径，也可改变编辑拓扑。
- 建议把 ed_undo.cc:823 的全窗口 Knife 检查提取为共享只读条件，例如 ED_undo_has_modal_knife(const bContext *)。保留原 undo 系列 poll 行为，在 repeat_history_poll 使用同一条件。ED_undo_is_valid 应在此期间返回 false，让 HUD 和弹窗灰显。ED_undo_operator_repeat 本身也应在任何列表/栈改动前拒绝，保护已经弹出的面板或延迟回调。repeat_history_exec 应在重排列表前检查，防止已打开菜单延迟提交。

## 验收

两个独立主窗共享同一场景和 EDIT_MESH。B 窗在已有撤销锚点后对侧面三角形做一次原生细分。检查该真实操作留在全局历史和 B 的 active_operator，保留其 number_cuts 与 ID。A 窗 Ctrl+Shift+X 后在未改动的四边形落三点，B 窗只查询菜单、原操作和撤销相关 poll，A 窗 Esc 丢弃预览，B 窗复查。三次 B 窗的操作、原件、完整几何、选择历史、步与活动索引必须一致。

三个 screen 入口和 ed.undo、ed.undo_history、ed.undo_redo 应按可用、不可用、可用转换。ed.redo 仅记录，不人为创建未来步骤。红例须有原生可调整操作、正常基线、活刀模态、原生撤销保护生效及恢复对照。未实际弹出参数面板，未发送 F9、G、撤销或重复命令，不能据此声称执行过参数变化或验证了回调层保护。验收只覆盖操作器准入，回调需另做代码审查。

```powershell
python -I -B -X utf8 "$repo/tests/python/axismeld_knife_repeat_guard.py" --blender $exe --fixtures "$repo/tests/python" --output "$work/repeat-guard01"
```

# 进行中的刀具复制与未保存修改

## 风险与边界

原件仍处在多切割预览时，Ctrl+D 已关联真实副本。editmesh_knife.cc 4546–4553 置 copied_while_cutting 并返回 RUNNING_MODAL，wm_event_system.cc 3020–3037 的 op_undo_depth 阻止 1361 的嵌套入栈。这是合并撤销所需的行为，但也跳过了 ed_undo.cc 108 的 WM_file_tag_modified。rna_main.cc 95–101 的 bpy.data.is_dirty 正是 !wm->file_saved。若刚保存过，此时用户可见的新增对象可能无法触发未保存提醒。

- 打开另一工程和新建的调用点在 wm_files.cc 3243 与 3031，提示条件在 196–199、5211–5217。新工程读取会在 246–247 移除旧 handlers，828–832 重建撤销栈，旧副本不能靠新工程历史挽回。自动保存定时器在 2386 遇到活动模态也会延后。仅对允许提示、无其它修改、且用户有途径发起切档的工程有此风险，不断言每个快捷键都能穿过刀具。
- 保存走 wm_files.cc 4098，非副本保存后的 ND_FILESAVE 在 wm_event_system.cc 638 将工程标为干净。因此同一条刀线中的每次成功复制都应即时标脏。若复现，建议在原有复制成功分支调用 WM_file_tag_modified，不提前 push，不更改文件读取或全局撤销。
- 工作区切换经 workspace_edit.cc 219 和 screen_edit.cc 1430，wm_event_system.cc 6037 的按区移除仅处理 UI，5583–5610 另会清空模态来源区域。不能推断刀具必然已结束或已经入栈。需另证切换后模态是否继续和旧视图是否存活。没有证据要求改动工作区或屏幕销毁。

## 唯一测试

私有窗口选中目标四边面，准备完活动刀具后另存全新 seed.blend。等通知完成后检查已保存状态，三次落点只产生预览，按 Ctrl+D 后检查真实未切副本和原选区、目录未改、未产生单独历史步以及立即标脏。保留同一刀线再用原生 Save As 执行到新的 first.blend，实际工程变干净后第二次 Ctrl+D 应再次标脏。以 Esc 安全结束本次刀具，不再测试撤销或关窗。离线保留两个文件的摘要、每阶段状态和撤销步。通过 libraries.load 仅读两个自建文件的对象和网格清单，不导入数据。不打开其他工程、不操作提示框、不声称验证了切档菜单实际可达性。

python -I -B -X utf8 axismeld_knife_duplicate_transition.py --blender <程序> --output <新目录> --fixtures <仓库 tests/python>。若界面允许正常结束而脏标记不成立，脚本保留两轮记录，正常退出后外层返回失败。

# 双系统窗口与同帧失效的复制验证

复用现有 duplicate_scope、panel_isolate_window 和 isolate_loop_events。每个进程使用独立私有桌面、工厂环境与 Maya 键位。命令行使用 `--blender <exe> --fixtures <主树/tests/python> --output <新目录>`。默认验证修正行为，`--baseline` 仅在明确复现原缺陷时通过，单独标记。

1. `--case windows` 创建第二个主窗口。要求两个无父级的不同 Window 和 Screen，共用场景与视层。A 仅显示 0、1、7、8，B 仅显示 1、2、3、8、9、10。在 A 真实点击面 1 并按 Ctrl+D，在 B 发 Z 和 Shift+Z。记录适配器和撤销前置回调所在窗口，逐阶段核对完整副本及原件选择、活动面、历史、局部位与实际像素。基线只接受复制后两个范围有效，撤销与重做后仅 A 丢失面范围、B 仍完整保留自身范围。失焦或未触发不能作为问题复现。
2. `--case xray` 顺序启动两个隔离进程。相同准备和选择后开启 X-Ray，在同一计时回调中立即执行原生 object.axismeld_duplicate_from_edit，或先等待至少一个目标视区 POST_PIXEL 再执行同一操作。开关到操作之间不得读取 axismeld_isolate_faces、counts 或调用依赖图更新强制失效。事后检查回退为普通局部视图、完整副本的评估局部位及可见状态。基线仅接受立即组副本不在局部位、重绘组在局部位。修正后两组都应按完整局部视图继承原件的位。此项专门使用同步调用控制重绘窗口，不声称用户能在任意两次物理按键之间稳定获得同帧。

保存每个独立进程的截图、states.jsonl、events.log 与 result.json，根 result.json 汇总。像素仅在全部历史操作结束后读取，X-Ray 两个重合物体通过局部位判定，不能只凭截图区分。禁止运行时通过隐藏副本或重新建立会话修补状态。

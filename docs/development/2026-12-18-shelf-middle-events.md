# 跨窗口中键重排验收

复用 axismeld_bar_controls_events.py 的私有桌面、工具架首按钮坐标、中文布局、鼠标移动、截图和隔离配置。新增 --drag-conflict baseline 或 candidate，旧入口不变。两个实际主窗口共享同一个 WindowManager。每页首项与第三项同为 move，两页其他命令顺序不同。

1. 先通过单窗拖动证明移动的是首项，同键第三项保持原相对顺序。之后将末项移回以准备冲突。
2. 在第一窗按住首项，第二窗通过真实 operator 切到同槽位也有 move 的另一页。松开仍交给原窗，验证基线误改第二页，候选不写入；另测不切页、第二窗移除最后一项，保留移除记录及备份。观察短时 Python profile 中实际进入的 shelf_drop.execute，避免把事件未送达当作拒绝。
3. 另做跨窗释放。第一窗按下后收到 WINDOW_DEACTIVATE，第二窗收到中键松开，两页都不应变化。之后在第二窗真的中键重排一次，证明新窗可继续使用。模拟事件只能说明该事件序列的分发，不能替代系统层物理鼠标捕获。
4. 结果写入 drag.jsonl、monitor.json、run.log 和截图。--drag-conflict baseline 只记录 reproduced，不能记为通过。

## 实测

旧版 06b5e1e16d5d 在 switch 和 edit 都返回 FINISHED 并改变错误的顺序。084430f29aa9 在同一组实窗操作中均返回 CANCELLED。中途移走焦点时没有投递旧的 drop，正常起拖及新窗口随后的重排均返回 FINISHED。两次均正常退出，未激活前台。

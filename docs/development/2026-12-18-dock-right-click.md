# M2 右侧竖排页签的右键菜单被区域边界快捷键吞掉

## 已核实

在 red01 的窗口外侧和 red02 的两视区内侧，右键原第一个竖排标签的按下、松开及导航未使菜单可见，不能据此确认旧菜单会误关。probe01/events.log 在同一 (1429, 744) 上记录左键进入 SCREEN_OT_axismeld_dock，但右键在 49–52 行只启动 SCREEN_OT_area_options、返回取消且标为 handled。左侧、顶部的对照则均记录 area_options 未处理并进入 dock。右边最右区域从 1138 起宽 281，点击处确实在区域外的停靠条内。

wm_window.cc 1232 将 Screen Editing 安装到优先执行的 modalhandlers。screen_ops.cc 的 ED_operator_screen_mainwinactive 通过条件是当前没有活动区域。screen_area_options_invoke 在找不到可拆分的区域边时仍返回 OPERATOR_CANCELLED，导致事件被消费，后续 wm_event_system.cc 5017 的停靠入口没有机会执行。该状态与悬停前已有区域有关，不将左右差异推广至每个布局。

## 最小处理与边界

仅在未命中原生区域分界线、原生预设为 AxisMeld_Maya_2026、右键按下且确实命中可见停靠条时让事件继续。仍由原有的停靠条分发代码核对区域、锁、模式及可用性。常规编辑区域、其他键位、活动边的拆分合并菜单和非目标工作区不变，既不伪造菜单也不跳过原有处理链。

验收以右侧中文竖排和焦距各异的三个原生视图为准，使用同点左键后取消作正对照。基线应在正确的操作器日志下没有菜单，且原视图全部保留。候选应显示真实菜单，在末项高亮位置实际点击并仅关闭指定非活动视图。同时核验左侧、顶部仍能正确分发。单独的菜单槽位候选须有其独立红灯，尚未确认前不并入本项。

在仓库根目录指定未创建的输出目录。旧版与候选各启动一次私有桌面，均不加载用户配置。

```powershell
python -I -B -X utf8 tests/python/axismeld_dock_popup_target.py --fixtures tests/python --blender $old --output "$work/right-red" --case right --baseline
python -I -B -X utf8 tests/python/axismeld_dock_popup_target.py --fixtures tests/python --blender $new --output "$work/right-green" --case right
```

`--case stale` 使用左侧竖排标签。基线只在截到有效高亮并且原第二个视图被旧命令删除时记录 reproduced。该对照不能代替右键分发验收。调试日志中的运行时地址只在当前进程用于核对实际编辑器身份。

## 窗口对照

right01 和左侧的 stale01 都出现了右键被分区菜单截获的记录。中文系统日志把 Right Mouse 显示为鼠标右键，基线的脚本初版误判，已改为核实实际事件、操作器、处理顺序和截图。084430f29aa9 右侧可以打开菜单并从末项关闭 35 mm 页签，原 52 mm 和 77 mm 页签保持，77 mm 仍为活动页。左侧菜单可达后的另一问题见[页签目标保护](2026-12-18-dock-popup-target.md)。

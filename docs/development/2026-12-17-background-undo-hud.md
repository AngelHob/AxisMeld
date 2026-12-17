# 后台运行可撤销操作后的面板崩溃

复测通过。Studio 单独进程的 True 和 False 两个最小用例都运行到调用后，混合测试输出 `AXISMELD_BACKGROUND_HUD_PASS` 并正常退出。打开图形界面后仍能添加灯光和撤销。

渲染器菜单回归中发现一个与渲染无关的退出问题。使用出厂空白文件，以后台方式为 VIEW_3D 的 WINDOW 区域指定上下文，调用 object.light_add('EXEC_DEFAULT', True, type='SUN')。官方 Blender 5.3.0 与上一版 Tide07 均在调用结束前以 0xc0000005 退出，同样调用传入 False 则正常。调用栈从 wm_operator_finished 进入 ED_area_type_hud_ensure，在 BKE_regiontype_from_id 处访问未初始化的 area->type。

保持物体创建、操作登记、撤销参数和报告不变。在 wm_operator_finished 完成操作后，仅跳过后台没有屏幕可显示的浮动操作面板处理，并在图形模式跳过尚未绑定区域类型的区域。原生图形模式仍验证灯光添加和单步撤销，后台在全新进程成对验证两种参数、物体类型与数量以及正常退出。

```powershell
& $exe --background --factory-startup --offline-mode --disable-autoexec --python-exit-code 1 --python tests/python/axismeld_background_hud.py
```

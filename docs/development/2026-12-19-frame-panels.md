# 在当前窗口的三维视区取景

本机 Maya 2026 的 createModelPanelMenu.mel 第 1724–1730 行保留当前视区 FrameAll、FrameSelectedWithoutChildren、FrameSelected。buildDisplayMenu.mel 和 defaultRunTimeCommands.mel 第 7393–7411 行定义的全视图三项由 fitAllPanels.mel 遍历 modelPanel。AxisMeld 六行均有命令，无需新增。原 display.frame_selected_all、display.frame_children_all 只传 use_all_regions，display.frame_all_panes 只遍历 context.area.regions，均遗漏 Panels 拆出的独立三维编辑器。

1. 保留原命令标识、Shift+A、Shift+F、Ctrl+Shift+F、个人键位以及当前视图的 A、F 和含子级取景。全视图三项统一用已有 m3_frame_all，目标取全部、选区、选区含子级。参数不继承上次执行。
2. 范围为当前窗口当前屏幕的可见三维编辑器。忽略隐藏或未初始化的区域、锁定物体或游标的视图、相机视图和其他编辑器。四分视图的锁旋转只约束方向，仍可原生缩放。全组均可取景时一次调用原生多分区方法，否则对自由区单独调用。view3d_from_minmax_multi 允许移动锁定摄影机，故不得把含摄影机的四分组整体传入。实际执行在对应区域上下文再次排除摄影机。
3. 复用 view3d.view_all(center=False) 和 view3d.view_selected(use_axismeld_children=...)。交给原生可见性、局部视图、子级追溯、平滑取景和视图历史，不改工作区、选择、图层、游标或场景撤销。组件按现有原生选区范围处理，面独显的附加绘制蒙版不在原生包围盒计算中，不保证仅框入蒙版内的顶点。空包围盒仍沿用原生无操作语义。

待验左右、上下、三视区和四分视图组合，局部视图与普通视图包含不同子级，锁定及普通摄影机、物体和游标锁定、另窗同场景、其他编辑器不变，选择与相机动画不变，工具架、热盒和自定义快捷键仍能调用。编译及实测后置。

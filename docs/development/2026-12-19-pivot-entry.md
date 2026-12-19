# 从组件遮罩菜单启动持续枢轴编辑

Shift+Q 的枢轴项走关闭式派发，不能列入 tool_command_rearms。view3d_axismeld_hotbox.cc 的 submit 先释放绘制状态，再派发 Python，随后才安装 release guard。同步 invoke 时旧模态仍占用窗口。Python 使用 space_axismeld_dock._after_hotbox_release(context, callback, defer=True)，等待原窗口释放触发键与鼠标。回调在原区域复核物体、数据、模式、选择与可用性后，以 INVOKE_DEFAULT、from_menu=True、toggle=True 启动原有物体或组件操作器。保留当前快捷键和每次操作的撤销归属。

WM 从窗口 eventstate 传入当时的光标位置及最近按键，不能把其 type 作为新触发键，Shift 可能还没抬起。原 D、Insert 和软选择仍须键盘非修饰键首次按下。菜单入口只在活动的 Maya 视区内，排除焦点已转移、界面锁定、已启动的新按压或变换、遮挡和导航。两路共同检查光标与原区域以及模态所有权，不豁免热盒、释放守卫或其他操作器。面板动画保留既有例外。

菜单不拥有触发键。操作器仅对实际按下的本次鼠标处理释放保护，Esc、回车和工具交接按已有持续编辑逻辑退出。待验两种松键顺序、重新按键、改选、切区失焦、重复进入及原 D 和 Insert。

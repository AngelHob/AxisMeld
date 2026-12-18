# Windows 菜单的窗口置前

Maya 2026 buildViewMenu.mel 的底部两行 RaiseMainWindow 和 RaiseApplicationWindows 分别走 showWindow MayaWindow 与 raiseAllWindows。AxisMeld 的视图前进、后退已在 pane.view 使用本窗的视图历史，不重复注册，也不更改相机、键图、屏幕布局或撤销栈。

沿用 menubar_actions 的 Windows 主菜单和热盒固定行，window.raise_main_window 和 window.raise_application_windows 对应 maya.common.windows 下同名尾缀。共用 wm.axismeld_raise_windows(all_windows=False)，执行前核对当前窗口管理器和真实来源。仅启用 Windows。只对明确请求的主窗调用 wm_window_raise。当前来源 HWND 必须为本进程前台窗口，迟到的调用取消。

- 主窗口按当前窗的 Blender 父窗关系确定。独立主窗以自身为目标，不用窗口编号或创建顺序推断。
- 全部窗口限当前管理器内的普通主窗及其常规子窗，先主后子，均排在来源之后。GHOST_WindowWin32::setOrder 不带 SWP_NOACTIVATE，全窗命令改用与 wm_window_restore_position 相同的本进程窗口句柄和 Win32 API，最小化窗口使用 SW_SHOWNOACTIVATE，再以 SWP_NOACTIVATE 调整层次，避免逐个激活抢夺焦点。Windows 原有所有者层叠规则仍生效。跳过临时屏幕、无宿主窗口和非正常父子关系。存在系统对话框时两命令均不可用，不主动关闭或绕过对话框。
- 保留原有最小化和输出窗口灰项。避免全局隐藏窗口或切换可能由外部程序共享的系统控制台。热盒原生固定命令及行校验与翻译由主线统一登记。

# R309 · 可撕下菜单的独立浮窗

使用 wm.axismeld_menu_window('INVOKE_DEFAULT', False, title=..., token=..., width=..., height=...)。调用方在主窗口提供非空 UTF-8 标题（至多 255 字节）、唯一的非空 ASCII 可见字符令牌（至多 128 字节，不含空格），尺寸为逻辑像素。使用主窗口 UI 比例和事件位置，窗口大小和初始位置受 WM 与系统边界限制。普通临时子窗可独立移动、调整大小或关闭，不使用模态对话、工作区复制、计时器或新的文件字段。

WM_window_open 使用 SPACE_EMPTY 与同步设置回调。只建立一块 Info 区域，仅创建 WINDOW，区域运行时拥有标题和令牌，不持有调用方指针。通过独立短时上下文打开，避免覆盖调用方区域、弹出菜单和 Python override。原生窗口关闭路径移除临时布局，子窗跟随主窗关闭。已用令牌拒绝重复打开，关闭后由 Python 管理令牌映射。其它临时 Info 窗口的查找跳过菜单，更新窗口标题时保留菜单名。

标记区域走原生面板初始化、布局、滚动及绘制，仅接纳 INFO_PT_axismeld_menu 顶层面板，普通 Info 继续绘制报告、使用原键图。Python Panel 使用 INFO / WINDOW / HIDE_HEADER，依赖只读 Region.axismeld_menu_token，非菜单区域为空串。原生通知驱动界面刷新。切换工作区时不绑定到新的来源，Python 分发须按令牌确认原窗口、工作区和编辑器仍可用。本模块不执行业务动作。

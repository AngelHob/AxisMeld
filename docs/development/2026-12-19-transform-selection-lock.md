# 变换工具内锁定鼠标选择

Maya 2026 statusLine.mel:280–297 与 defaultRunTimeCommands.mel:21050–21058 操作 selectPref -xformNoSelect，initialLayout.mel:49 初始关闭。[命令说明](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/selectPref.html) 将范围限定为变换工具中的选择。没有据此将左拖重新绑定为变换。

- context.window_manager.axismeld_transform_selection_lock 直接注册在 WindowManager。运行时布尔值，默认关闭，所有 Maya 窗口共享，不写配置、场景、快捷键或撤销历史。不锁定对象属性。界面调用者可直接使用 RNA 读写。
- 只处理 AxisMeld Maya 预设与标记布局的非临时 3D WINDOW 区域、物体与编辑网格模式、当前真实 builtin.move / rotate / scale 工具。Q 及其他工具、原生兼容布局、菜单和脚本选择保留。只限制左键，包含 Shift、Ctrl 和组合修饰。只读预高亮不属于选择，保持可见，点击约束不再获得实际选择动作。
- industry_compatible_data.py:781、3095 的点击、双击环、最短路径，以及 Select Box / Circle / Lasso 回退按操作器 ID 精确识别。匹配后跳过相应键图项，保留其他动作。拖动回退例外：wm_event_get_keymap_from_toolsystem_ex 可能把框选放在变换键图之前，若直接跳过会意外启动下层变换。仅已匹配的选择拖动在这里结束路由。手柄与工具本身已经优先命中时不干预。
- 不改原生选择算法、预亮、模态键图、UI 文本处理、操纵器、MMB、临时吸附、Ctrl 建模命令及 Alt 导航。自定义键图中映射到同一组选择操作器的左键也受开关限制，第三方自有操作器及命令内部主动选择不在范围。

待统一验收 W/E/R 空白与物体点击、修饰键、框/圈/套索回退不变选且不移动、双击与最短路径、真实手柄与 Shift 操作、Q、已启动模态、不同窗口/布局及关闭恢复。界面与翻译单独接入。

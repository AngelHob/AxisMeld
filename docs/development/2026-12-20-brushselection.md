# 在专用大纲选中已载入笔刷

Maya 2026 scripts/startup/defaultRunTimeCommands.mel 1999–2006 的 SelectAllBrushes 选取 brush 节点。Blender 对应集合取自当前 Main.brushes，含本文件已载入的本地和链接笔刷，不扫描磁盘或导入资产。不激活笔刷，不进入绘画模式，不更改物体、视图层或已有大纲选择。

原生 Blender File 树在 SO_FILTER_ID_TYPE + ID_BR 下仍有库父行（tree_display_libraries.cc）。outliner.select_all 向整树设置标志且会发出场景选择通知。outliner_context.cc 的 selected_ids 依据树中 TSE_SELECTED 与 TSE_SOME_ID 取 ID，因此此处需要专用大纲操作器。

- outliner.axismeld_select_brushes，EXEC_DEFAULT，无参数。限 Maya 预设和工作区的普通主窗口 3D WINDOW。有实际 Brush 数据才允许打开。无撤销步骤和文件数据写入。
- 用独立上下文打开单区临时大纲。WM_window_open 传非空 area_setup_fn，绕过 wm_window_open_ex 按区类型自动复用任意临时窗口的逻辑。只复用本功能标记且仍为同源笔刷树的单区临时窗口。用户更改类型筛选、开启同步、正在输入搜索或执行模态操作时不接管。标志仅在运行期，不随复制或文件保存继承。
- 由原生 outliner_build_tree 同步构树，清除旧区域选择和活动标记，只对真实 Brush ID 设 TSE_SELECTED，逐级展开库父项。无需依赖首次绘制时序、模拟按键或 Python 定时器。仅刷新专用窗口，不调用场景同步、物体激活或重命名。

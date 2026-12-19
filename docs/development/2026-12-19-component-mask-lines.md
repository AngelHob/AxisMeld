# R14 Shift+Q → 线 → 网格边（保留选边）

Maya 2026 startup/buildSelectComponentMM.mel 第 80–94 行把多边形边、
等参线和裁剪边列入 Line 组。Blender 没有三者共享的拾取域，东位只接
当前一个可编辑网格的边域。南位 Polygon Edges 与 Alt+Q 保持原清空语义，
西位继续拾取等参线。Points 东位已经能进晶格，保留原方向，南位说明该路径。
局部轴只有显示功能，不冒充可选择的旋转轴。

新命令 selection.mask_lines 沿用原有键盘遮罩的窗口、目标及释放保护。菜单刷新
只查上下文。拒绝多选、覆盖、组件独显和禁止拾取的对象。执行时若有不能由边表示
的独立选点、残留隐藏选区或不一致的选择，保持原模式和选择并提示。

EDBM_mesh_make 会按场景记录的上次选择域冲刷。物体模式进入前只取当前网格的
选边和已选面周边，在 Blender 原生 mesh.select_mode 切换后按 BMesh 遍历顺序
还原，不从相邻顶点猜测边。编辑模式直接保留原选边。面和端点随原生边域冲刷，
不保证原活动面、顶点历史或无边表示的选区。不得直接赋值 ToolSettings.mesh_select_mode，
其 RNA setter 会遍历所有窗口。无需持久状态或场景数据层。操作单步撤销。

整合时按原流程更新 view3d_axismeld_mask_rows.inc。待验 mask_lines 检查场景
曾用面域时的独立选边、已选面周边、孤立点拒绝及原南位清空。

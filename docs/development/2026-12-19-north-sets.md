# 北区西北 · 集合成员关系与透视图

Maya 2026 startup/HotboxNorthMenu.mel 的 NW 调用 Persp/Relationship Editor 布局。AxisMeld 现有 selection_relationships 是针对选择快照的确认窗，不能替代常驻分区。本项在左侧新建集合成员视图，右侧保留原透视。仅覆盖 Blender 集合直接成员，不映射 Maya 分区、快速选择集或依赖图。

复用 North 布局的单透视起点、松键后复核、原生区域拆分、回并和下一布局。用第一副区的 SPACE_OUTLINER 身份区分本方向与东南、西南布局里的附属大纲。源区历史里已有大纲则拒绝。只有本次新建的关系区在初始化时关闭 SO_SYNC_SELECT，防止点选集合后 outliner_select.cc 将树中已清空的物体选区经 ED_outliner_select_sync_from_outliner 回写视图层。点击集合名或图标仍走 OL_ITEM_SELECT_DATA 激活集合，用户可在原生界面再开启同步。

新页用 SO_VIEW_LAYER，隐藏物体内容及按物体父子关系重复展示的条目。tree_display_view_layer.cc 仍调用 add_layer_collections_recursive 并按集合直接归属列出物体，支持展开子集合、原生拖放和搜索，不改其它大纲。专用标题与直接成员操作由整合方接入，须配套发布，显示当前实际目标集合，不以树的焦点推测成员目标。

view3d.axismeld_north_membership.poll() 在大纲上下文核对窗口、场景、工作区、屏幕、唯一来源三维区的运行期记录、来源区域及完整布局和编辑器栈，只提供身份判断。成员操作另在源视区复核物体模式、选区、目标集合与编辑安全。用户更换分区或大纲显示模式后不得回并未关联编辑器。修改搜索、展开、同步属于页内操作，不改变所有权。布局锁仍由原生拆分及回并控制。无新增持久配置。

待验为嵌套集合与多重归属、跨面板选择保持、手动开启同步、布局替换后的保护、单透视与下一布局往返。整合时统一生成 zone.north.relationships 的许可记录。

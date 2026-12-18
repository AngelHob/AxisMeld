# 热盒 Show → Isolate Select → Bookmarks 的编辑入口

Maya 2026 others/createModelPanelMenu.mel 用 buildBookmarkMenu 依当前编辑器动态生成独立显示书签，创建命令单列。AxisMeld 的 maya_menu_catalog 保留静态参照，viewport_actions.insert_lists 单独注入 display.isolation_list。现有原生弹窗在热盒关闭后才枚举用户数据，符合 2026-12-17-hotbox-lists 的约束。

同一批书签在视窗 Show 菜单支持编辑，在热盒 open_named_list 却被 manage=False 去掉了齿轮。沿用 2026-12-18-view-bookmarks-edit 的交互，热盒名称仍用于召回，旁边只绘制既有编辑齿轮。沿用原生 AXISMELD_OT_isolation_bookmark 校验当前视窗、对象或面身份、可写性与确认对话框。保留单独的创建行，热盒弹窗内不再加创建。空列表保留提示，名称和令牌不进入热盒快照、历史或静态目录。

数字键仍按保存项序号召回。仅当首个可编号按钮属于两类书签召回时，跳过同类无文字的编辑齿轮。保持首项为创建的视窗菜单、其他原生菜单及方向键顺序。沿用旧命令和中英文名称，无新增权限。

编辑弹窗明确区分面独立显示、对象独立显示和普通视图书签。只复用前两者已有的独立显示操作器，不更换数据、令牌或读写逻辑。普通视图书签仍由另一操作器管理。

待验中英文热盒，数字键 1、2 与方向键，编辑和取消，两个视窗的来源校验，对象和面混排、只读项、存储失效、空列表、顶部创建及普通视图书签不回退。开发期间未运行任何检查、宿主或编译。

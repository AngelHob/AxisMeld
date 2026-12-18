# 目标焊接的点到点工具

现有 Merge Last 依赖选择历史并处理所有选点。物体与组件标记菜单的 Target Weld 尚未适配。专用点工具通过原生独立工具键位接收 LEFTMOUSE / CLICK_DRAG，普通单击不启动。Industry Compatible 衍生预设对这个工具保留左键，不转换成中键按下。菜单负责激活工具，不直接执行网格修改。

复用 em_setup_viewcontext 和 EDBM_vert_find_nearest。拖动开始使用真实按下位置，保留对象与数据会话、区域、起点和网格计数。WM_GESTURE_STRAIGHTLINE 只画拖动线，不做吸附或移动。松开时重新拾取原点和目标，只提交两个不同的有效点。从空白处起拖时交回原生选择。已有起点时释放到空白、相同点、Esc、右键、失焦、上下文失效或 WM 交接均丢弃预览。按键由现有 WM 识别，避免硬编码 Q/W/E/R。直线无命中着色。独立工具图标使用原生 VCO 几何文件，空心双点指向实心目标。公开派生仓库不接受新增 LFS 对象，因此这个 1,214 字节文件以普通 Git 二进制保存。仅在 AxisMeld 编辑网格的点域开放入口，不抢占 Blender 原有工具。

单个可写物体、单用户普通编辑网格与纯点域，不支持局部视图、透显、形态键或邻接隐藏。拒绝同面非相邻点，以免隐式切分面。相邻点焊接时共边及退化面可按原生命令消失，源点属性不保证保留。与选择无关，其他选中元素保持原生规则。只用 mesh.merge LAST 同一 pointmerge，传入显式两个顶点和 vert_target，保留目标顶点与坐标，不改自动合并或吸附。使用原生法线处理与一次 UNDO，无可误重放的坐标参数。

核对位置为 editmesh_tools.cc 的 merge_firstlast、bmo_removedoubles.cc 的 bmo_pointmerge_exec、editmesh_select.cc 的 EDBM_vert_find_nearest 和 wm_event_system.cc 的 wm_event_tool_handoff。原生 straightline_oneshot 会无视子 exec 返回值，故独立处理松开与取消，仅复用手势绘制。没有新增投影、相交、吸附或合并算法。私有窗口已核实目标属性和坐标、无关选点、一次撤销、释放到空白、四边形对角点拒绝与 Q 交接。空白起拖已通过带 AxisMeld 工作区标记的框选检查。失焦、跨区与重做在 L04 待验。

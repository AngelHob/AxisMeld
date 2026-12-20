# 视区标题栏的目标画面

四视图的标题栏没有自己的 RegionView3D。为 Area 提供只读 axismeld_active_view_region，返回同一区域当前显示的三维 WINDOW。Python 调用方先判断 Maya 面板，有直接窗口上下文时优先使用该窗口，否则再从属性取 Region 和 .data。操作前按窗口、Area 和 Region 重新核对来源。无返回值时停用相关动作。

单幅可见时直接使用。多幅可见时采用 ScrArea.region_active_win，显式复核 BKE_area_find_region_active_win 返回项的链表索引，排除其首幅兜底。隐藏、未初始化或无有效三维数据的记录不参与操作。只在当前活动空间的 regionbase 查找，不跟踪鼠标，不持有跨事件指针，不增存档字段，不改原生操作器行为。

原生记录由 WM_operator_region_active_win_set 在可登记操作完成时写入。单纯悬停和未登记的导航不能保证更新记录。若区域重排后同一索引仍有效，只能遵循 Blender 当前记录，不能还原历史布局。

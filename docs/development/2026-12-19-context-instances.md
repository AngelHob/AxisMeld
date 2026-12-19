# 物体右键定位集合实例

Scene Assembly 位置对应 Blender 的“选择引用此物体的集合实例…”。仅在 Maya 布局的三维视图物体模式，捕获已选活动网格。打开右键只判断来源与视图条件，显式启动与确认时才收集候选。使用当前视区 selectable_objects、visible_get 和物体禁选标记，只列 instance_type 为 COLLECTION 且 instance_collection 有效的实际实例物体。按集合身份缓存 all_objects 的精确物体身份匹配，包含子集合，不沿成员自身的实例关系展开，不按名称或共享 Mesh 判断。列表说明集合归属，不宣称成员在实例内部一定绘制。

对话框按实例名字和来源集合展示，可选当前一条或全部。列表不保存 RNA 目标引用。确认前重新定位原视图，复核工作区、局部视图、源物体与数据、视层选择和可替换范围、完整候选与集合身份。不复用过期索引。无匹配或失效时取消，不清空选择。由 context_history._apply_changes 执行一次可撤销的选择替换，保留不可选范围，不写集合、显隐或实例关系。

screen_context.cc 的 selectable_objects 只判断 BASE_SELECTABLE。视区相机的附加过滤使用 `SpaceView3D.axismeld_camera_hidden` 调用绘制和点选使用的 ED_view3d_axismeld_camera_hidden。仅过滤实际受限制的相机视图，保留其他物体与视图。集合实例、NLA 片段、修改器上下游的名单与选择替换共同使用；替换时保留在相机视图中已被过滤的选择。批量指定材质仍须全部选中项可见，若有被过滤的目标则整批退出。

待验直接集合、子集合、同名或共享数据、嵌套实例、过滤或锁定、空匹配、来源变化和撤销。本次不运行测试或编译。

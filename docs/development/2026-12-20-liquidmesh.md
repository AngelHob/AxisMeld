# 修改 → 转换 → 当前帧液体网格副本

maya.common.modify.convert.fluid_to_polygons 的 FluidsToPolygons 原行仅映射 Blender Mantaflow 液体网格当前视区快照。保留原件、选择、材质引用和模拟器，不接气体等值面、粒子转面、历史节点、序列或重建。

## 区分结果与输入

blenkernel/intern/fluid.cc 的 create_liquid_geometry 只建立三角网格，缺顶点或三角面就返回空；BKE_fluid_modifier_do 未得到结果时复制输入网格。只允许原始网格含非三角面、唯一几何修改器为可见液体域、视区求值结果非空且所有面为三角形。只放行 Blender 可自动附带的液体粒子系统，MOD_particlesystem.cc 不改变拓扑。拒绝形态键、其它修改器、全三角原域和未匹配对象。仅限暂停的整数帧、未偏移、已烘焙的模块化或全部缓存且在已处理范围内。physics_fluid.cc 的全部烘焙使用数据暂停帧，模块化另检查网格暂停帧。回放会触发模拟，拒绝。此项只承诺复制视区当前结果，不读取磁盘缓存或保证外部缓存文件完整。

## 不触发求值

只取 ViewLayer.depsgraph 和 evaluated_get，不请求刷新依赖图。mesh_convert.cc 的 mesh_new_from_mesh_object 在 preserve_all_data_layers 为真时可能重新运行修改器，因此使用 meshes.new_from_object 的默认复制路径。复用 convert_type_displace._geometry 对当前结果作有限值检查和摘要。开窗和确认复核视窗、场景、对象、数据、变换、当前帧、缓存设置、材质和结果，显示帧与规模。限 150 万点、200 万三角面和 600 万边，控制同步内存。菜单轮询只看条件和计数。

确认后一次撤销。仅将新网格物体链接到本场景根集合，禁渲染，默认向世界 +X 挪开，允许原位。新物体无模拟、粒子或动画，留用原材质引用。链接为最后一步，不刷新时间或视层，失败只清理本次新建物体和网格。拒绝剪切变换或不可写上下文。后续关注普通域盒、缺面帧、取消、换帧、回放、域伴随粒子、多余修改器及独立网格的撤销。

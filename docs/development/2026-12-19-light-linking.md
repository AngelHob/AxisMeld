# 灯光链接关系编辑器

Maya 2026 的 WindowMenu.mel 调用 LightCentricLightLinkingEditor 和 ObjectCentricLightLinkingEditor。relationshipEditor.mel 分别以灯光和物体为查询键。本适配只读取 Blender 灯光物体的接收器集合，排除阴影链接、发光材质、实例展开、可见性计算和最终光照推断。

两个入口复用窗口灯光编辑器的 Maya 视区与物体模式限制。打开时固定视区来源、活动对象和选区。灯光中心要求选中活动灯光，面板沿用 properties_object.py 中 OBJECT_PT_light_linking 的控件。原生加号将其他选中对象加入接收器，打开不会创建集合或改选择。物体中心针对选中的活动几何体，打开时在本视层按灯光物体反查，按集合缓存直接成员。rna_collection.cc 的 objects 与 collection_objects 对应同一 gobject 链，仅配对读取直接条目的 light_linking.link_state。子集合继承、默认照亮关系与跨视层灯光不在结果内。

反查列表显示打开时的包含和排除。选择一条后复核灯光、接收器集合、直接关系与源选区再显示原生面板。由布局同时绑定 object、active_object，沿用 Blender 的 context_active_object 与模板的 collection、id 目标。为避免库存选区误加入，反查时仅单选允许直接编辑。仅对可见本地可编辑的灯光、独立接收器集合开放编辑。共享集合、链接、覆盖和动画目标保守拒绝。沿用灯光编辑器的原生弹窗属性撤销许可，仅增加灯光链接面板自己的操作器，避免在重做面板启用。原生控件立即生效，关闭不会撤销，切换来源后需重新打开。菜单轮询不扫描视层。

待后置验收包含原生新建和移除接收器、包含与排除互换、隐藏灯光和共享集合守卫、选区变化、嵌套集合不误判及双视窗来源。

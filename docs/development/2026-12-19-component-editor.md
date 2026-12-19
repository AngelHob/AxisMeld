# Windows → General Editors · 组件编辑器 · 活动顶点权重

Maya 2026 的 startup/defaultRunTimeCommands.mel 中 ComponentEditor 打开 componentEditorPanel，others/componentEditorWindow.mel 还管理蒙皮权重归一化等。AxisMeld 首版只提供活动顶点已有的 Blender 顶点组权重，不提供多行表格、历史节点或组件绑定。通道盒 Component Transform 原有 Item 页入口保持不变。

## 浮层

- 现有 VIEW3D_PT_vgroup 只由区域拥有，无法直接按名调用 wm.call_panel。按 graph_buttons.cc 的 GRAPH_PT_drivers_popover 做法，在 view3d_buttons.cc 单独注册 VIEW3D_PT_axismeld_vertex_weights。区域列表持有面板，WM_paneltype_add 只登记查找指针，退出由 WM_paneltype_clear 清表，区域统一释放。独立 context 防止侧栏重复显示。
- 入口 window.component_editor 由菜单和热盒按原有来源令牌解析并在原窗口、3D 主区域执行，热盒先释放。执行重新判断实际上下文，不在本模块寻找其他视区。C++ 限 Maya 工作区、3D 主区域、当前编辑网格并复用 view3d_panel_vgroup_poll 和 view3d_panel_vgroup。打开不切模式、修改选择、切换 Item、展开或重置侧栏，不要求解锁布局。
- Python 限单个本地可编辑的单用户网格，点模式、非局部视图及非独显、暂停播放。按 BM_mesh_active_vert_get 对齐选择历史尾项，必须为可见的已选顶点，原有 deform 层上至少有一项有效组权重。框选缺少活动点时提示单击目标。保留原生子集过滤，若只显示骨骼组等可在面板改为全部。
- 只有用户操作原生控件时才会发生编辑。锁定组、归一化、移除权重、复制至其他选点及 X 镜像沿用原生语义。浮层开关不写入工程、不单独压撤销。

待验菜单与热盒释放、折叠及锁定布局、空选择历史、过滤与锁组、原生数值编辑及撤销、移除最后一个权重、关闭后原 Item 状态、应用退出释放。

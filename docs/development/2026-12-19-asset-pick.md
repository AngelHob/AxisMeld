# Q/W/E/R 选择 · 点选最近资产物体

## 范围

沿用 [早期分析](2026-12-19-asset-centric.md) 与 [Maya 官方资产选择说明](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-A7BA2418-A28B-4BED-B07E-D1F1D4420F88)。Maya 的容器可发布属性甚至跨分支指定变换目标。这里明确采用更窄的 Blender 语义。建议标题“点选最近资产物体 / Pick Nearest Asset Object”，说明“单击物体时沿自身及父级查找首个标记为资产的物体。未找到则照常点选。与按层级根点选互斥。”Q/W/E/R 共用一个视区状态，不根据当前工具猜控制器。

只认原始 Object 的 ID_IS_ASSET（DNA_ID.h:743，对应 obj.asset_data，已有 modeling_common_ops.py:498）。不查 Mesh、材质、集合、集合实例引用的数据块、库来源、分组名、普通父级或资产浏览器选中状态。集合实例保留原生实例化物体命中，不穿透实例，也不改变资产标记和场景。

## 最小接线

- 当前根拾取是 SpaceView3D.axismeld_pick_root，状态行 space_axismeld_masks.py:99 和热盒 zone_west.py 的 zone.west.hierarchy 共用。保留两个入口、命令和原根算法。新增 SpaceView3D.axismeld_pick_asset，默认关闭，跟随同一视区 runtime，不存工程。使用 eView3D_Runtime_Flag 的第 31 位，按 DNA_screen_types.h 的 UILST_FLT_SORT_REVERSE 先以无符号值移位再转 int，以非零判断，不改变 SDNA 结构及两个 options 字节。RNA 两个 setter 开启时互斥，关闭时只清自身，不恢复上次模式，不改对象类型遮罩。异常双开优先旧根，避免两次提升。
- tool_hotbox.py:70、85、161 的 tools.{select,move,rotate,scale}.select.container 东南原位替换为复选命令，建议 selection.pick_asset。走 tool_actions 的可用性、状态和执行，限定 Maya 三维视区物体模式，允许空选开关。同步原生固定白名单和对应菜单声明，不新增状态行按钮、热键或常驻控件。
- view3d_select.cc:3876–3881 保持 object_click 现有判断。:3847 的 Maya、OBJECT、非枚举、非 object_only、非编辑条件保持，改成解析 Ordinary / Root / Asset 三态传给 ed_object_select_pick。仅在 :3074 现有处理骨骼及轨迹之后、清空选择和切换模式之前替换 basact。保留原根分支，新增资产分支，无父对象无需提升。
- 当前命中自身是资产就保留自身。否则沿 Object.parent 从最近到最远找首个带标记者。借用根拾取的 Set<Object *> 防循环，损坏链拒绝；必要时只记录最内层标记并继续走完父链以排除环。没有标记返回原始命中。查父链每次只做 O(层深) 工作，不枚举全场景。
- 区分“没有标记”和“有标记但不可选”。后者与已有根被拦截一样，释放 gpu 并立即返回 false，不走空白清选，不退到子物体或外层资产。要求原命中及目标同属当前 ViewLayer，可由 BKE_view_layer_base_find 找到，均为 OB_MODE_OBJECT、BASE_SELECTABLE，沿用 ignore_image_empties 和 ED_view3d_axismeld_camera_hidden 等过滤。不能因中间普通父级未标记就停在该父级。

## 保留和边界

industry_compatible_data.py:777–786 的普通点击、Shift 切换、Ctrl 中心、Ctrl+Shift 中心切换沿用同一目标解析。物体模式下 Ctrl 的 object 属性不会触发强制 object_only（view3d_select.cc:3753）。选择手柄在 :2812 已产生 basact_override，也走最终提升。保留 :3158 起的 SET/ADD/SUB/XOR、已选非活动对象的原生激活规则、Outliner 同步和一次撤销。不得另写 Shift 逻辑或先选子物体再改父级。空白点击原样处理。

不改 PRESS 选拖、手柄拖动、菜单枚举、框圈套索、变换锁、宏、脚本 EXEC、重复命令、其他模式或 Blender 布局。没有 CLICK 的工具不承诺资产提升。view3d_axismeld_preselection.cc:83 限编辑网格，不重定向。view3d_axismeld_hotbox.cc:2402、2456、2466、3173 的右键组件、物体建模和空白菜单直接查询鼠标下原件，须保留原物体 UID 与旧选区校验。不要修改 ED_view3d_give_nearest_selectable_base_under_cursor、GPU 选择 ID 或通用过滤函数，避免把右键操作作用到另一对象。

待统一验收嵌套两级资产与普通根、命中自身、无标记、最近标记禁选、Shift 与中心、两视区及根开关、右键和拖动不变。沿用现有选择遮罩下拉内的拾取开关区，不新建一排工具按钮。实现阶段未运行。

# 标准工具架的交互式基本体入口

Maya 的 Interactive Creation 适用于创建菜单和工具架。本树主菜单与拖入的 # 菜单按钮经 menubar_runtime 调 adapter 或 modeling_adapter，热盒经 hotbox_runtime.dispatch 启用 invoke。标准工具架保留旧短 ID，在 space_axismeld_layout._button 中仅用原生添加操作器 poll，AXISMELD_OT_shelf_action.execute 直接执行 EXEC_DEFAULT，因而在交互开关打开时仍落到游标。G 与 Edit > Repeat Last 使用 screen.repeat_last 的已执行操作，保持原生重放与原有最近命令策略。

仅在 Maya 主窗口物体模式的真实标准页槽位，对现有 _OPTION_ROWS 明确对应的基本体主行借用菜单分派。Poly Modeling 的球、立方体、圆柱、圆锥、圆环、平面，以及 Curves 的 NURBS 圆和 Surfaces 的球、圆柱各用所属交互开关。当前实现尚不支持某种放置时继续原生游标入口；已要求放置但来源不可用时禁用，不偷偷立即创建。默认 surface 是 Blender 的曲面，不能替换成平面；空心圆也不替换成圆盘。

现有配置只有原始短 ID、样式、页及槽，没有默认/手加来源字段。标准页上与原按钮同义的同 ID 统一处理，不限定位置；自定义页的短 ID、明确原生调用、菜单 ID、选项、修改图标文字和右键管理语义保持。交互按钮捕获视图、页与版本，点击时复核槽内容和交互条件。沿用原生操作器的等待鼠标、交接和撤销，外层不持有模态。无新工具、键图或配置迁移。

待验默认页与自定义页、单次和连续、旧配置、开关状态变化、主菜单选项、第一次点击与取消、当前工具交接、G 重复、编辑模式和工作区切换。

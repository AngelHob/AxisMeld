# 三维视图物体右键的 UV 集入口

仅限 Maya 三维视图物体模式下已选的活动本地网格，沿用热盒的捕获复核、context_attributes._target 和 UV 组件的忙碌保护。context.uv_set_editor 只传来源与 viewport._stamp 打开现有 axismeld.uv_viewport 的 map_list。不会代为执行任何更改。完整编辑器内原有创建、传播及渲染层等按钮仍由用户显式选择，保持原模块的作用范围。

context.choose_uv_set 使用独立的只读名称快照和临时列表索引，显示当前物体、网格、原活动层、渲染标记和共享提示。多选不批量切换。共享同一网格的物体共用活动 UV 集，确认前提示。无层或仅一层时不能切换。确认前恢复来源上下文并复核工作区、视层、物体、数据、用户数、选择、图层顺序、身份与原生角色。只调用 axismeld.uv_sets 的 active_set，传现有单层索引与 sets 的来源凭据。RNA 的 active_index 对应 uv_maps_active_set，渲染角色单独由 active_render 控制。三维视图下原模块 _auto_load 直接返回。外层提供一次撤销，不创建图层、不切换模式、不操作其他网格。

待验空层、共享、多选、打开后重命名或切换目标、保持渲染角色、取消与一次撤销。未运行或构建。

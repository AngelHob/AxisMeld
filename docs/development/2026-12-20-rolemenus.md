# R205 · 当前视区的物体子类筛选

在 Show → Viewport 原行复用 VIEWPORT_FILTERS 和 ADAPTED_VIEWPORT_FILTERS。主菜单与热盒按原始标识、路径、空 RTC 匹配，保留参考中的 subdivison_surfaces 和 Subdivison Surfaces 拼写；实际标签按 Blender 范围显示。紧凑菜单也调用 axismeld.viewport_filter，共用状态和执行门控。Playblast Display 同名项不参与。

SpaceView3D.axismeld_hidden_roles 位 0 到 7 依次是 AxisMeld 标记的构建平面、视区启用细分曲面修改器的网格、刚体物体、刚体约束物体、视区启用流体域的网格、视区启用布料的网格、视区启用碰撞的网格和物体级 Holdout。单项只反转自己的位，置位为隐藏。物体可同时符合多个条件，勾选表示本项放行，不能越过其它过滤。状态不扫描物体，不改物体、物理、渲染、选择或视层数据。

只允许 Maya 工作区与键位的当前 3D 视图，单项限物体模式。第 0、1、4、5、6 位要求网格总开关打开；总开关关闭时取消这些子项的有效勾选，保留其状态。其余位可跨类型，不推断单一父开关。沿用原图像空物体的独立开关。全部显示恢复类型、图像和子类，全部隐藏仅关闭已有类型开关，不清除子类。普通类型组切换保留细项。

后续关注同物体多角色、编辑态、缺少新 RNA 的宿主、父类型开关重开、All / None、分割视区及热盒与紧凑菜单的一致性。

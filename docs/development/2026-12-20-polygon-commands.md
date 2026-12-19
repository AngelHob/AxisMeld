# R123 多边形主命令的交互放置

沿用 R116 的会话开关、交接和原生 interactive_add。仅扩充 creation_hotbox.PLACEMENT，不增加菜单、工具架按钮或命令身份。圆盘继续由 adapter 的 CREATE_OPERATORS 路径分发，另外六种由 modeling_adapter 在原有命令解析与场景检查后分流，供顶栏、热盒、个人工具架共同使用。选项格和齿轮等未适配形状仍走原操作器。

按 polygon-placement 约定，DISC 使用 CUBE，PYRAMID 使用 CONE，SOCCER_BALL 与 PLATONIC 使用 SPHERE_UV，PRISM、PIPE 与 HELIX 使用 CYLINDER。七种都从中心拖动且固定底面比例。仅 Maya 物体模式交互主行启用，要求宿主同时有对应形状、基类枚举及重复属性。两个多面体、管和螺旋还须具备 m3_polygon_extra 的位置、旋转和放置开关。缺能力回到原命令，不启动相似的普通工具。宿主具备能力但视区、集合或模态不合法时由已有检查拒绝，不偷偷改成游标创建。

显式 invoke=False 的可用性与执行传同一参数，重放保留原创建行为。最近命令菜单主动点击仍按原 dispatch 交互调用，RUNNING_MODAL 不新增历史记录。工具切换通过已有 handoff_target 在上一手势释放后再由 start 复核，不改变旧工具回退、NURBS、编辑模式和显式原生按钮。

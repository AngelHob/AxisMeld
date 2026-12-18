# 变换约束中的沿边滑移

Maya 2026 commonSelectionConstraintsOptionsPopup.mel 第 46–52 行使用 xformConstraint 的 none、edge、surface 三种状态，沿法线另设开关。这里仅提供“沿边滑移（W 中键，点或边）”。E、R、表面滑动与沿法线保持原状。每个视区的 SpaceView3D.axismeld_move_edge_slide 是运行时布尔值，默认关闭，打开后连续拖动均有效，切走 W 后休眠。Off 清除此位，不改场景、工具参数、选择或键位。

沿用现有 axismeld.axis_drag 中键按下事件，只拓宽拖动的 poll，不影响清轴 Esc。显式持轴优先。仅 Maya 预设及布局、编辑网格、W、无修饰中键、非 Tweak。临时吸附键或已启用的 Make Live 仍走原有移动路径，滑移期间使用 Blender 原生滑移吸附，不模拟 X/C/V/J 的二次覆盖。Alt 导航、Shift 手柄、左键变换、其他工具和原生命令不变。

每次手势开始再读取单一编辑网格的选择域，顶点调用 TRANSFORM_OT_vert_slide，边调用 TRANSFORM_OT_edge_slide。显式设置 release_confirm 与 use_clamp，移动、取消、锁定形态键、自动合并、吸附、交接和撤销由原生变换负责。无额外模态、撤销或预先挑选。滑移初始化失败不回退到无约束平移。面独显、多编辑物体、空选、面或混合域、隐藏几何和选中的孤立点拒绝。仅在触发时扫描隐藏几何，不在菜单轮询遍历网格。原生滑移没有按独显掩码求邻接的保证。

统一验收时对照连续两次 W 中键、Esc、撤销、非法边分叉、隐藏及独显、已持轴、临时微调、Alt 与 Shift、已开 Make Live、切换工具和关闭后恢复原操作。

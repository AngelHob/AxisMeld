# 交互式创建平面与平面曲线

Maya 2026 others/performPolyPrimitive.mel 1230 行把 Plane 交给 CreatePolyPlaneCtx。Disc 使用单独的 performPolyDisc，保留其原来的游标和参数入口。AxisMeld 已有 Blender view3d.interactive_add 的基底矩形、吸附、宽高锁定、中心绘制、工具交接与 NURBS 连续放置。平面类复用同一个操作，在有效基底松开时直接确认，跳过深度阶段。预览无效或退出时不写几何。一件物体一次原生创建，切换新工具只提交有有效底面的当前预览，不再启动下一次等候。

沿用 primitive_type='CUBE' 的放置基底，增加隐藏且跳过保存的 axismeld_planar 枚举，默认 NONE。物体模式、Maya 界面键位、明确的 wait_for_input、当前视图和同一活动集合才能启动。MESH、MESH_REPEAT 分别是单次和连续多边形平面，必须与 axismeld_nurbs='NONE' 搭配。PLANE、SQUARE、CIRCLE 分别传现有 NURBS 命令，与 axismeld_nurbs='ONCE' 或 'REPEAT' 搭配。后端不认识某种模式时不能按普通立方体入口执行。比例由实际预览宽/深的一半和单位 Z 组成，旋转沿用放置矩阵，圆在基底显示内切椭圆。多边形使用 MESH_OT_primitive_plane_add。Blender 平面命令声明了 scale，但当前执行把空值传给了放置矩阵。仅在隐藏、不记忆的 axismeld_placement 显式开启时把预览比例传至现有 new_primitive_matrix，普通添加平面的尺寸语义不变。NURBS 保留曲线与曲面类型，不转网格。现有设置关闭、参数格与其它不支持交互放置的形状继续走原路。

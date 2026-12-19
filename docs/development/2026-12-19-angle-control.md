# Q/W/E/R 的相连面角度选项

原命令 selection.constraint_angle 切换拾取约束。相邻参数格 selection.constraint_angle.options 只设置原 3D 视区的角度，沿用 selection_constraints.available 对面域、隔离及多物体编辑的实际条件。仅 Maya 布局和 AxisMeld_Maya_2026 键图。打开、确认及取消均不触发拾取或切换约束。

* 热盒派发使用 _after_hotbox_release，待释放守卫退出后在原窗口、工作区、视层、区域和视图打开。排队与确认时复核来源、编辑对象和原角度，保留纯值，拒绝过期操作。
* 使用普通 0–180 度输入，不随场景旋转单位变化。当前值为 -1 时读取 operator_properties_last('mesh.faces_select_linked_flat').sharpness，原生默认 1°。输入新度数即改为定制。勾选跟随并确认可恢复动态跟随。仅确认时将弧度或 -1 写给 SpaceView3D.axismeld_pick_angle，原生 last 不赋值。
* 不设 REGISTER 或 UNDO，不改工程、选区、工具或按键。待统一验收手工 0° / 180°、跟随切换、取消、切换编辑对象或区域后的拒绝和多视区独立性。

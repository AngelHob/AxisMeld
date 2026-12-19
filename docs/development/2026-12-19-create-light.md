# 创建灯光选项

Maya 2026 的 defaultRunTimeCommands.mel 将定向光、点光、聚光、区域光选项交给对应的 perform…Light(1)。AxisMeld 保留 workflows/rendering.py 的四个 object.light_add 正文。四个 object.create_light_<类型>.options 共用 axismeld.create_light_options，kind 固定为 SUN、POINT、SPOT 或 AREA。

沿用 Blender 的 Light RNA 和 properties_data_light.py 中的实际属性。太阳光强度用 W/m²，其余功率用 W，聚光功率是未限制锥角时的等效值。太阳光设置角直径，点光与聚光设置光源半径，聚光还可控制光束角和边缘柔和度。区域光可选正方形、矩形、圆盘或椭圆及相应尺寸。仅 EEVEE 的非太阳灯可设置自定义截止距离。无 Maya 强度换算，不切换渲染器。

弹窗只持有参数及来源快照，取消不建数据。限定物体模式、原视区、灯光可见可选、可写且不跨场景共享的活动集合，不进入局部视图或局部集合。使用 Blender 的 add_object_align_init 读取游标位置及当前添加对齐偏好。确认时复核视图、活动集合、渲染器、放置矩阵和选择。

原生 object.light_add 在创建时即切换选择。选项改用同一原生灯光数据类型，先配置新建灯光和物体，再链接到指定集合并选中。这样无需猜测活动项是否属于本次操作。失败仅移除本次新建的 ID 并恢复原选择，成功由外层 UNDO 提供一次撤销。正文、现存灯光、首选项及场景相机不变。

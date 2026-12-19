# 蜡笔当前帧转曲线或管状网格

Maya 2026 的 PaintEffectsToPoly 和 PaintEffectsToCurve 分别调用 performPaintEffectsToPoly / performPaintEffectsToCurve，布尔参数区分正文和选项。这里只有 Blender 蜡笔普通折线笔画，不转换 Maya 笔刷、材质、填充、压感或动画。Paint Effects to NURBS 不接。

## 原生路径和边界

object_add.cc 的 convert_grease_pencil_to_mesh 经过 curve_to_wire_mesh，只输出线。convert_grease_pencil_component_to_curves 合并笔画时未套用图层局部变换。两条路径均使用 retrieve_visible_drawings，可能受多帧编辑影响。保留原件的路径还经 get_object_for_conversion 复制中间数据。这里直接读取当前整数帧（包括保持帧）并应用未绑定的图层局部变换，经物体矩阵得到世界点，在新建传统三维 Curve 中构造 POLY 样条。曲线保持开闭。多边形输出用原生圆形倒角、端盖和 meshes.new_from_object 求值，只接受有面且有限的结果。等半径按世界长度，急弯与交叠不保证无自交。显式清理自建临时曲线。

仅支持物体模式单选本地蜡笔，当前图层或全部可见图层。跳过隐藏层、隐藏笔画与隐藏材质。拒绝局部视图、修改器、父级、遮罩、分组、特效及非折线等不明确来源。只读当前帧姿态，不烘焙源动画。限制总笔画、控制点和圆截面预算，不在菜单绘制时展开点。非空结果仅在当前可写集合可见可选时发布，选择新对象，默认不渲染。取消无写入，异常仅清理本次结果并恢复来源选择，外层单步撤销。

正文使用全部可见层、原位输出，网格使用默认半径和封盖。独立选项可仅选活动层、沿世界 X 偏移，网格可设置半径、截面分辨率、开口端盖。确认前重读窗口、区域、场景、视层、帧、物体、目标集合及所有输入笔画。集中验收包含保持帧、闭合、隐藏层、非均匀缩放、输出面、过期拒绝和撤销。

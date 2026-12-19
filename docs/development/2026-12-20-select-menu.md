# 选择相似的物体模式入口

Maya 2026 startup/buildSelectMenu.mel 第 270–281 行提供 SelectSimilar 和 SelectSimilarOptions。others/performSelectSimilar.mel 提及物体匹配，容差字段针对多边形组件。沿用 AxisMeld 已有两条命令、主菜单和空格热盒行，网格编辑保留原菜单与原选项框。物体模式明确使用 Blender 的活动物体，主行追加同类型物体，选项格提供同类型、同物体显示色、共享物体数据、使用活动材质四个条件，后两种跨类型可能性及颜色允许显式限制同类型。不模拟 Maya 几何相似度或自设容差。

复用 object_select.cc 的 object.select_grouped(TYPE/COLOR) 与 object.select_linked(OBDATA/MATERIAL)，固定 extend=True。颜色按原生 RGB 近似比较，材质按对端任一材质槽引用活动物体的活动材质，数据按数据块身份匹配。复用 context_view.selectable 筛除当前相机隐藏对象，遵守原生可选与局部视图范围。context.cc:1621–1634 的 visible_bases 和 selectable_bases 分别取 visible_objects 和 selectable_objects，执行单次原生操作时用临时上下文传入同一受限候选范围。已有选择、活动项、数据和模式不变。

仅可见、已选且可选的活动物体提供参考，右键继续按当前选择而非悬停替换。选项对话框打开与提交时校验来源、活动物体、选区及参考值，按提交时的实际可见候选追加。不给空材质或空数据执行无效命令。操作器只承担一次原生撤销，不记录为可重放命令。保留原有分组/关联命令、网格独显限制和按键。待验顶部、热盒、右键、相机过滤、同名不同材质、局部视图、取消、撤销和编辑网格回归。

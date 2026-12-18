# 选择相似的选项方块

保留 12 月 18 日 selection.similar 打开原生标准菜单及 Face Regions 的行为。只有 SelectSimilarOptions 和组件右键 select_similar.options 指向 selection.similar.options。顶部与空格热盒通过 maya_options._selection_option 校验父行、方块及两个 RTC。组件右键通过 AXM_context_modeling.hh 的精确子行和 selection_wide 对当前网格选区执行，鼠标下的物体不替代选择。无需改默认键位、重放或主行。集成时更新模型命令派生许可表。

按 editmesh_select_similar.cc 的 select_similar_type_itemf 取当前宿主 RNA 中的点、边或面标准，混选采用点优先、边其次。不同构建的 Freestyle 项按实际注册项出现。仅对原生确实使用 compare 的计数、长度、面积、周长、折痕与倒角等开放比较。边夹角在求解中固定相等，方向与法线用角阈值，顶点折痕实际也读取阈值。没有给无效参数挂控件。

ToolSettings.select_thresh 无公开 RNA，默认不向原生命令传 threshold，沿用当前值。用户可显式指定原生阈值并看到共享默认值提示。范围同原生 0–100000，法线和方向阈值以 π 为单位，边夹角为弧度。确认执行 mesh.select_similar 一次，沿用原生隐藏过滤与多物体编辑，内部调用关闭额外撤销，由弹窗操作器承担一步撤销。打开或取消不操作网格。无选择、非交互、面独显、源视图或编辑对象或当前域选择及隐藏状态变化时拒绝提交。快照只在打开与确认取，非完整几何或属性版本，未改变选择和元素计数的几何编辑按确认时的原生数据计算。

待集成后验证三入口及原主行、混合域和可选构建项、比较和阈值、隐藏及独显、取消、切换对象或选区与单步撤销。本次仅交付候选。

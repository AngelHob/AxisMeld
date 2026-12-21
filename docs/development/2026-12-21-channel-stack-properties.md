# Channel Box 在 Properties 中的分栏与输入

2026-12-21

原生 Properties 的 WINDOW 只在当前 mainb 为 BCONTEXT_AXISMELD_CHANNEL 时接管 Channel Box。保留 3D View 的 UI 后备入口。两处共用现有分隔线、各自滚动条、输入定位和裁剪命中。由四个 axismeld_channel_bar、axismeld_channels、axismeld_layer_bar、axismeld_layers 根面板决定分区，使用各自注册前缀 PROPERTIES_PT 或 VIEW3D_PT。面板缺失、搜索或拖动面板时使用原生布局。

输入复用已有通道标签范围、Ctrl 多选、数值行框选、点分量、批量和相对值编辑、图层重命名及眼睛连续拖动。只放开通道专属入口，工具设置、集合与属性编辑器手势沿用原作用域。切到其他 Properties 页后撤销分栏的活动、悬停与拖动状态，保留用户调好的分隔比例。普通属性页不能消费分栏事件。

验收时分别从 Properties 首项与无宿主后备页操作。拖分隔线，分别滚动上下区，切换显示层与动画层，编辑对象与姿态通道、Ctrl 跨行、Alt 批量及中键操作，拖过多个图层眼睛并取消。再切到对象页和材质页验证原生滚动、搜索、输入正常，切回检查分隔位置与命中。实际交互需图形验收。

## Properties 三段扩展

从上到下为 Channel、Modifier、Layer。中段的 PROPERTIES_PT_axismeld_modifier_bar 和 PROPERTIES_PT_axismeld_modifiers 始终保留，后接原生 modifier 上下文的实例根面板，子面板继承根的裁剪；折叠、重排、RNA 与撤销仍归原生面板。上下区和中区各有独立滚动偏移，短窗口允许各区标题随本区内容滚动。两条分隔线均从底边起按万分比存储，原 channel_split_get/set 管下线（Properties 2600，旧两段 3400），新增 channel_modifier_split_get/set 管上线（5300）。单线拖动受邻线和最小可用高度约束，双击只复位该线，取消恢复拖前状态。无宿主的 VIEW_3D 后备维持两段。验证空修改器、多个修改器展开/折叠、跨区滚动命中、改窗口高度、切页及重新打开后的两条线。

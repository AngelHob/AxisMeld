# R562 显示层线框色

## 继承和一致性

原始、已同步的 ViewLayer 中复用 P 和 T 已有路径门控。按每次可见路径将最近一个非根集合的有效 _axismeld_layer_wire_rgb 传给子层。只接受整数 0 到 0x1ffffff，低 24 位按 sRGB 原样保留，忽略第 25 位；黑色是有效指定值。未设、类型错误和超限值不覆盖上级。主集合直接链接视作无颜色。

先按集合归并路径，再按直接成员网格的原始 session_uid 归并。多父集合各次出现都继续深入，子层可重新明确同色。任一未设色路径或色值不一致均保留原生颜色，不允许第三条路径恢复覆盖。只输出当前 Base 可见的网格，绘制端另行排除实例和不适用的显示状态。

## 调用

draw_axismeld_layer_colors.hh 提供 axismeld_layer_wire_colors(view_layer, v3d) 返回颜色表，以及 axismeld_layer_wires(view_layer, v3d, r_templates, r_colors) 覆盖写入模板集合和颜色表。组合入口只做一次可见标记预查，无标记时不收集成员和 Base。单独 T 和 P 的入口与行为保留，公用的层路径遍历可传递布尔或颜色值。仅本次绘制持有临时集合索引，不触发同步，不保存指针或更改数据。

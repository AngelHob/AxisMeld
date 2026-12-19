# 目标焊接的中点模式

Maya 2026 scripts/others/targetWeldContextProperties.mel 38–42 和 targetWeldContextValues.mel 的 mergeToCenter 对应目标与中心两种落点。AxisMeld 已有 builtin.axismeld_target_weld 和共用的工具设置页，现只露出拾取半径。增加一个默认关闭的工具属性 merge_to_center，作用于之后的拖动，沿用现有入口与快捷键。设置本身不改几何或选择，不影响普通合并、自动合并或其他工具。

编辑器 editmesh_axismeld_weld.cc 的点分支默认继续显式指定目标。原生 bmo_removedoubles.cc 的 bmo_pointmerge_exec 在给定 vert_target 时忽略 merge_co，因此开启时走原生中心合并路径，只传目标在前的两个顶点及其中点，按原生规则平均顶点数据。边分支直接传给现有 weld_edges 的 center 参数，按边界配对逐端取中点，保留原生面朝向检查与属性插值。两种情况均沿用原拖动、重拾取、单物体、可见性、撤销、取消及法线保护，不改底层算法。

待集中实窗观察同一对点默认保留目标、开启后居中、非共点边界逐端居中，Esc 不提交，一次撤销及工具切换后设置保留。

# Vertex Face 的活动面角颜色

沿用 modeling_mesh_ops.py 的原生颜色约定和 context_colors.py 对内部属性的排除。mesh.color_attributes.active_color 必须指向本地可编辑、非库覆盖 Mesh 上已有的 CORNER 颜色属性，按名精确取当前包装 BMesh 的 loops.layers.float_color 或 color。bmesh_py_types.cc 通过 py_handle 重用编辑包装。只在一次调用内持有层与 loop，不建层、不变更活动属性、不修改索引、模式、选择或隐藏。

调用者提供已建立的面与顶点索引，负责单用户限制、视窗独显范围、交互期间的身份和拓扑复核、更新与单步撤销。键为 (面索引, 顶点索引)，同一顶点在不同面上独立。隐藏面、隐藏顶点或任一相邻隐藏边不参与。sample 取不到时返回 None，matching 只在可见面角中比较场景线性 RGBA 的四通道绝对差，每通道都不大于给定非负容差才命中。调用者再与视窗范围求交。

公开值使用场景线性 RGB 和未做颜色变换的 Alpha。bmesh_py_types_meshdata.cc 的 MLoopCol 只在字节与归一化数值间转换，因此 BYTE_COLOR 使用原生 mathutils.Color 在 sRGB 与场景线性间转 RGB，写入由 Blender 量化并限制到可存储范围。FLOAT_COLOR 保留有限的高动态范围数值。assign 去重并先收集全部目标及原始四通道，遇失效或隐藏键整批拒绝，异常按存储值原路恢复，返回底层存储真正变化的数量。空键集和重复写入相同值不增加计数。

集中待验两种存储的跨面接缝、半透明与非标准色域、隐藏和重复键、非法键整批拒绝、同色无变化、写入中断回滚和一次撤销。本轮只交付纯数据操作模块。

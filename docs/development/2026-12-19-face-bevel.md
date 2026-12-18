# 面选区边界倒角

Maya 2026 的 contextPolyToolsFaceMM.mel 在东向调用 performPolyBevel 3。performPolyBevel.mel 对纯面选择先用 convertToSelectionBorder 得到边界，再执行 polyBevel3。相邻已选面之间的公共边不作为倒角输入。原 mesh.bevel_edges 继续接受边选择，保留原快捷键和操作流程。

Blender 的 region_to_loop 会切到边选择，还可能选中开口裸边。原生 bmo_bevel_exec 会直接略过非流形边。因此这里在单份独立编辑网格上按选面两侧取异或，仅把闭合、两侧有面且绕向一致的流形边界交给原生 bevel。保留面模式，成功后选择倒角产生的面。偏移按局部长度、默认 0.01，分段 1–32，轮廓 0–1，限制重叠，不自动合并。边界共顶点分叉、整壳无边界、退化输入、隐藏、独显、共享、形态键或多对象编辑拒绝。最多 4096 个选面，按分段平方限制转角开销。

主项 mesh.bevel_region_boundary 立即执行，.options 用原生参数框，确认时核对对象、数据、拓扑数量和所选面序号。弹窗不接临时悬停预选。沿用 editmesh_axismeld_vertex_extrude.cc 的 BMBackup 与属性层布局保护。仅完整得到有效新增面后提交，失败释放副本，取消不写入，单个可撤销操作器支持 F9。

待集中验收时，用立方体单面及相邻两面核实四边和六边输入，确认公共边无倒角条带。对照取消、撤销、全选闭壳和开口边界的选择历史。

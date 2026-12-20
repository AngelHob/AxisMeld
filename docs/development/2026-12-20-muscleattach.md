# R768 表面附着

## 原生依据

Maya 2026 scripts/muscle/cMuscle.mel 的 cMuscleSurfAttachSetup（3331 起）把面上的第 1、3 条边或成对所选边交给 cMuscleSurfAttach，默认两轴各 0.5，并输出位置、朝向。NURBS 参数点另走独立分支。cMuscle_fixSurfAttachForPolySmooth（3490 起）从最早的 polySmoothFace 之前接出中间形状。

本仓 blenkernel/intern/object.cc 的 give_parvert、ob_parvert3 在求值顶点上计算三点重心与朝向。通过 rna_object.cc 的 parent、parent_type、parent_vertices 和 use_parent_final_indices 直接设置新空物体。editmesh_undo.cc 支持 UNDOTYPE_FLAG_ENCODE_PRE_MEMFILE_SUPPORTED，ed_undo.cc 在新增 ID 时纳入前置 memfile，要求全局撤销并由最外层一个 UNDO 操作负责。

## 接入范围

- deform.surface_attach 在一个本地编辑网格上按可见三角面、四边面逐面创建空物体，或由同一个四边面的两条对边指定该面。按面绕序前三顶点跟随，明确四边面取三点重心。无 NURBS、任意多边形或跨面双边猜测。每次最多 64 个挂点，防止大选区误建大量对象。
- 允许保序变形修改器，不尝试重定义拓扑变化的索引。只读 BMesh，以顶点遍历次序建立索引，不改索引、不退模式、不改选择。菜单轮询用选择数量，派发和确认核对视区、对象、帧、修改器、选择与角点。新对象放场景根，异常仅回收本次新增 ID，回收失败保留撤销。
- Fix 保灰。Blender 关闭 use_parent_final_indices 只改变最终网格的索引解析，不能读首个细分之前的变形。GitHub 检索到的[三点父级资料](https://github.com/wlk-r-dev/blender-manual-4.5/blob/main/modeling/meshes/editing/vertex/make_vertex_parent.md)也只涉及顶点跟随。复制修改器栈会引入与原驱动不再同步的副本，不采用。已有挂点依赖原顶点顺序，拓扑编辑后需重建。

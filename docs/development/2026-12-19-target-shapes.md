# 在选中顶点复制或擦除形态键

Maya 2026 scripts/startup/defaultRunTimeCommands.mel 10731–10745 与 10779–10793 将 Erase 和 Clone 交给 setMeshSculptTool。按 [Autodesk Sculpt Target Tools](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-E8B40C4F-9AFD-49C4-B1BC-E2B13A75D730.htm)，前者去除当前目标的变形，后者从指定目标复制到当前编辑目标。此处仅适配同网格的顶点选择范围，不提供连续笔触、跨对象复制或修饰键临时切换。

保留 Blender 的 Blend from Shape 通用命令。新增两条工作流使用 editmesh_tools.cc 的 mesh.blend_from_shape，强制 add=False，按当前 BMesh 中同一点取另一形态坐标。擦除限定为基形，克隆限定为相对同一基形的兼容来源，不自动切换活动键。正文显示来源、目的、点数和 100% 混合确认，方格可设大于零至 100% 的单次混合比例。唯一来源预填，多来源需要指定。仅写原生操作可处理的选中可见点，外层一次撤销。

原生会处理全部编辑物体并可能应用 X 镜像，故要求单个本地单用户静态网格、纯顶点模式、无镜像、无局部视图、无修改器及动画。活动键须为未锁定、未静音、无顶点组、无下级、相对基形的目标。拒绝选择中混有隐藏点。仅在打开与确认时核对 BMesh 形态层顺序、键身份和选点坐标，包括来源坐标。上限 256 个键、100 万点、65536 个选点、262144 个候选采样。防止失效来源落回基形及无效操作。编辑中无拓扑改写，不触碰其他目标或选择。

R3 用例 target_vertices 覆盖原始菜单与方格、撤销、过期选择拒绝、半量克隆及擦除后的非目标数据。

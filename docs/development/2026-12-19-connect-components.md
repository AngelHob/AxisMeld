# Shift + 右键的单次连接

本机 Maya 2026 contextPolyToolsVertexMM、EdgeMM、FaceMM 均区分 ConnectComponents 与 EnterConnectTool。前者通过 defaultRunTimeCommands.mel 的 polyPerformAction polyConnectComponents n 0 一次执行。后者启动 dR_connectTool。按 [Autodesk polyConnectComponents](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/CommandsPython/polyConnectComponents.html) 的相邻路径条件及[边中点规则](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-04D4FE26-68AE-4247-9297-592AB4575A94.htm) 限定适配范围。面带两端的落点明确采用 Blender 对边，不断言与 Maya 每一种端点相同。

- 点域复用原 mesh.connect_path。保留原有选择历史和可用性判定，主菜单 ConnectComponents 默认映射不变。
- 边、面域新增 mesh.connect_components。仅选中的连续对边或共边四边面带一次中点连接。面带最少两面，中间面必须经过相对两边，首尾按共边的对边收尾。允许闭环，禁止岔路、断路、折角、多解或非流形。边模式选新连线，面模式选分割后的面。面带两端外侧若有相邻面，仅随共边增加中点，不向外延长切线。
- 保留原 mesh.connect_edges 的 Connect Tool 可调切线数窗口与原 Ring Split 自动扩整环。选项框无对应参数不接。不实现混合域、滑移、边流、构造历史。

复用 editmesh_axismeld_loop.cc 的编辑器保护与 BMesh 备份。限单一可编辑网格、无共享、形态键、对称、隐藏和局部视图。在操作前检查完整带的相邻性，调用原生 BM_mesh_esubdivide 后核对新增点、边、面、所选分割线及其两侧面。任何不合预期的结果恢复备份。一次原生撤销，不切换组件域。

待集中验收：三张相邻四边面及局部选择两端有未选邻面的面带；多段断路和拐弯应取消；边域无弹窗单切与既有多切参数窗分别可达。未运行。

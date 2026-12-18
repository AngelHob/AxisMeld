# 为曲线副本逐点创建 Hook

Maya 2026 的 startup/defaultRunTimeCommands.mel 将 ClusterCurve 放在 Select 下。others/clusterCurve.mel 遍历每条 NURBS 的 CV，逐点创建 relative cluster。AxisMeld 保留这一行，标成「逐控制点钩挂（曲线副本）」。已有 Deform 中的 Hook Selected Points 只建一个控制器，Point on Curve 仅控制端点，两者保留。

仅支持物体模式单选一条静态、本地、可编辑、无父级、无变形栈和形态键的传统 3D NURBS。复用端点工具的可见性和输入限制，开放、端点夹紧且全部控制点可见，2 至 32 点。逐点建立原生 Hook，限制最大 32 个修改器和 32 个空物体。确认时列出名称、数量、同位置副本、默认不渲染及世界空间限制。拒绝对话框期间来源、几何或视区变化。取消不创建对象。

新建独立 Curve 数据副本与空白 Object，按原世界变换放在当前可用集合内。副本和空物体名以 Hook Curve 和 CV 01 等开头，由 Blender 保证唯一。每个 Hook 只引用一个 CV，目标设好后设置静止逆矩阵，权重和控制点坐标不改。控制器独立于父层级，移动副本物体不会自动带走控制器。调整形状请移动空物体，修改拓扑后索引不保证稳定。保留原件显示与渲染，选中首个空物体。失败删除本批产物、恢复选择，清理异常保留撤销。

本机原生 MOD_hook.cc 支持 CV，rna_modifier.cc 提供 vertex_indices_set 与 matrix_inverse。[上游实现](https://github.com/blender/blender/blob/main/source/blender/modifiers/intern/MOD_hook.cc) 为 GPL-2.0-or-later，本项目直接调用已内置的 API。GitHub 的 [Softwrap 手册](https://github.com/jeacom25b/Softwrap-Manual) 涉及拓扑转移，无可核实的同义 SoftMod 实现和授权，未引入任何第三方代码。

其余运行时命令保留灰项。Maya [Solidify](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-CharacterAnimation/files/GUID-A8CCAFCD-D38D-4FE2-9CBD-7C3ED221F7E6.htm) 保护受变形的局部刚性，Blender 同名修改器添加厚度。Tension 的张力保持不能用平滑替代。AddTweak 创建独立的历史微调节点，SoftModTool 进入可持续调整的软变形工具，比例编辑和一次性位移不具备这些语义。后续集中确认非单位变换、单个控制器位移及撤销。

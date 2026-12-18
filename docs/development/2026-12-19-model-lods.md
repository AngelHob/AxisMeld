# 静态 LOD 网格副本 · 2026-12-19

## 命令和限制

本机 Maya 2026 的 defaultRunTimeCommands.mel 2113–2142 将三项分别交给 performSetupLod、performLODGenerateMeshes、performDeleteLod。performLODGenerateMeshes.mel 25–110 行基于 polyReduce 支持多级目标，默认一个等级，含按顶点减少量等策略。此处仅映射生成副本。主行生成单级，目标保留原三角面数的 50%。选项可选 1–3 级，每个百分比直接相对原件，要求依次递减。Blender 的 Collapse 将目标作为保留率，实际数可能不同。按实际三角面数报告，等级间不允许重复、倒序、空结果。选项只作用本次，不写默认值。

performSetupLodPercentage.mel 43–71 行连接相机、焦距与阈值，performDeleteLod.mel 110–145 行拆解对应输出并恢复状态。Blender 普通集合及现有 Collection from Selection 没有这些连接。保留 Group、Ungroup 灰项。不装运行时回调，不自动切换。旧 ReducePolygon 和原生减面修改器不动。

## 准入、生成和回退

仅支持在普通物体模式选择一个本地可编辑、独立、可见的静态网格。拒绝父级、形态键、动画、修改器、约束、刚体、实例、顶点组、物体级材质覆盖、受追踪组件数据和不可靠的输入。输入至少四个多边形，最多 30 万三角面，禁用局部视图。弹窗按源视区、场景、原物体、网格、变换与几何规模校验，不按名字追认。

使用新建临时物体和独立网格副本，不复制原物体的绑定或场景集合关系。只向临时物体添加 Blender 原生 DECIMATE/COLLAPSE。每一级均从同一原始网格独立求值，按 bpy.data.meshes.new_from_object 的完整数据层路径获取结果。结果是新静态网格，无减面栈或外部来源；共用原有数据材质，不承诺拓扑变化后的属性插值无差别。源物体、选择、视区和渲染设置均保持。新建集合最后一次挂入当前场景根，默认关闭该集合的视口与渲染显示。报告使用实际集合名，提示从大纲视图按需启用。只回收本次新建的数据，任一等级失败整批撤回，若连清理都失败则明确警告并保留一次原生撤销。

## 依据

- source/blender/modifiers/intern/MOD_decimate.cc 102–181 和 blenkernel/intern/mesh_convert.cc 831–879 给出原生输入限制、折叠与求值路径。
- [BlenderTools 的 LODGenerator.py](https://github.com/ProdiG66/BlenderTools/blob/main/Scripts/LODGenerator.py) 依赖 bpy，通过复制物体和网格逐级添加减面。[原仓许可证](https://github.com/ProdiG66/BlenderTools/blob/main/LICENSE) 为 MIT，2025 Jan Enri Arquero，复制或分发重要代码需保留许可与版权说明。此处仅作工作流对照，未引入代码、面板、脚本或依赖，避免继承原物体元数据。

待集中阶段关注一级、三级、保留率错误、后级无法减面时的整批恢复、集合重名保护、源与选区不变及一次撤销。开发阶段不执行验证。

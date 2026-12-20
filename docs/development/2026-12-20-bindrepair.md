# R855 受管表面绑定的两项修复边界

两项保持禁用。现有受管 Surface Deform 能识别整项修改器和目标对象，不能保证只修复受损的点并保留其他点的原始绑定，也没有肌肉系统的松弛预计算数据。本轮不新增命令或写入路径。

## Auto-Fix Invalid Sticky Bind Points

本机 Maya 2026 scripts/muscle/cMuscle.mel 第 185–188 行进入 cMuscleWeightDefaultUI.mel 第 286–305 行。入口逐系统选择相关组件，调用 cMuscleWeightDefault -fixsticky，再恢复选择。MEL 没有给出插件逐点判断公式，不能以当前位移、距离、零权重或接近原点代替。

- Blender 的 MOD_surfacedeform.cc 第 943–980、1270–1328 行区分稀疏跳过与整项绑定失败。稀疏绑定允许零权重点缺记录，绑定失败可能释放整份数据。第 1691–1713 行读取文件时，若某条绑定的顶点索引或权重数组读取失败，会把该条长度归零、指针置空。这个内部状态能说明该条不可用。rna_modifier.cc 第 1850–1852、7975–8024 行的 is_bound 仅看顶层 verts 指针，未公开单点索引、插值权重或缺失列表。
- MOD_surfacedeform.cc 第 1489–1525 行检测部分拓扑计数变化，目标增点还可警告后继续。计数相同不能证明点序一致。muscle_bind._tag 和 _binding 校验对象、网格及唯一专有修改器，未保存绑定时逐点映射、目标拓扑和原始姿态。即便在内部检测出损坏记录，也缺少把缺项安全对应到当前点的依据。
- object_modifier.cc 第 3439–3467 行的 surfacedeform_bind_exec 切换整项绑定。原生没有把重算后的单点合回旧绑定的操作。另建副本全量绑定已有 [R829](2026-12-20-musclerest.md)，丢失目标且明确指定替代物已有 [R838](2026-12-20-musclerepair.md)。两者均不能承诺保留完好点的旧绑定。

## Re-Initialize Setup Data on Muscle System

cMuscle.mel 第 176–179、1003–1051 行调用 cMuscle_prepareRelax，清除 smoothData 和 relaxData 中的邻接、边界、三角形等预计算项，再调用 cMuscleRelaxSetup -gen。受管蒙皮只持有单个 Surface Deform，未建立这两类缓存。重新求值、添加平滑修改器或重建绑定副本均不能恢复此状态。

重新评估的前提是具备可追溯的点序和基准、能逐点诊断并保留其余绑定的受支持接口，或者受管系统确有可重建的独立松弛数据。

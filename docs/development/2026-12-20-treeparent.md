# 大纲中键拖动的父子关系提交

参考 [Maya Outliner](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-2F03F58A-DC9B-4A6E-9BA4-8CA5FDE7BC34) 和 Blender 的 outliner_dragdrop.cc、object_relations.cc。调用方解析实际行、收集顶层源、负责操作器撤销。非空目标建立普通物体父子关系，空目标清父级，保留当前帧世界姿态、选择和集合归属。已有目标相同的项跳过，全部无变化返回失败。

求值前只记录来源和原父级 UID、当前视层选区和活动项以及界面身份。调用一次 CTX_data_ensure_evaluated_depsgraph，之后从当前视层按 UID 解析，来源、上下文、选区或层级失效则取消。以真实求值世界矩阵为基准。拒绝隐藏、不可选、非本地或不可编辑、非普通父级、路径跟随、循环及依赖反馈，拒绝会改变其他场景的源物体。受约束、动画、刚体或锁定的子对象不参与改写。

先用临时变换通道运行原生矩阵分解与重组，确认无不可逆父变换、剪切丢失或非有限值。模拟只用于可表示性筛选，不能代替依赖图求值。批量提交期间不再评估依赖图。带上下文的 parent_set 会逐项重新求值，所以使用 object::parent_set 的普通对象重载，按原生 keep_transform 相同顺序应用世界矩阵、重置父级排序、写入父逆矩阵；清除使用 object::parent_clear 的 CLEAR_PARENT_KEEP_TRANSFORM，保留变形修改器。所有可拒绝分支均在第一笔写入前，成功后统一标记关系和通知。

# 活动刀具内复制与单步撤销

本文保留早期设计与风险推演。Maya 的 hover01 和 cancel01 实机对照已确认，Esc 丢弃预览并保留副本。现行实现与验收以[刀具内复制](2026-12-18-knife-duplicate-handoff.md)和[窗口关闭](2026-12-18-knife-duplicate-close.md)为准。

## 最小路径

1. WM 仅根据实时候选项将匹配的编辑网格整物体复制转给 Knife。复用 wm_event_tool_handoff 的来源区域、实际获胜键位、模态覆写、禁导航、禁连发及数值表达式保护。既有 Confirm/Discard 会向原工具合成确认/取消，并在完成后透传原键，不能用于此分支。不要在 wm_event_system.cc:2993 的 handoff 判断期间执行复制，此时尚未进入 3009 的撤销保护。
2. 在 Knife 的 modal 内检查隔离范围仍有效，直接执行 WM_operator_name_call(C, "OBJECT_OT_axismeld_duplicate_from_edit", wm::OpCallContext::ExecDefault, nullptr, nullptr)。只在 FINISHED 时将本次刀具状态的 duplicate_committed 置真，后续失败不能清掉之前成功。消耗该键并返回 RUNNING_MODAL，不透传、不重走 Python finish_edit，不重采编辑物体或添加副本进刀具。
3. Q 按原流程提交。editmesh_knife.cc:4298–4314 的两阶段切割只遍历初始化时收集的 objects。object_add.cc:5200–5237 依靠真实选中组件，预览点不会变成选区。editmode_load 不释放编辑网格，editmesh_utils.cc:342–356 将编辑修改及形态键刷回原 Mesh。即使 5382 重建图，editmesh.cc:93–105 要求可映射 evaluated 编辑网格与原件共享 BMEditMesh，否则 editmesh_knife.cc:4038–4050 直接取原件。没有发现必须重建 BVH 的证据。
4. wm_event_system.cc:3009–3024 给 OPTYPE_UNDO 的 modal 包一层 op_undo_depth。内部 Exec 完成经 1799–1803 到 1361 时深度仍非零。Q 完成后深度归零，3071–3078 的外层 FINISHED 才产生一次用户可见的撤销。无需手调深度、分组或 push。不要把改拓扑的刀具标为 duplicate-only，ed_undo.cc:269–293 的特殊分支仅供保留未改几何的独显范围。

## 两部分数据

- ed_undo.cc:507–511、568–588 检出编辑模式外的 ID 增删等改动。editmesh_undo.cc:1683 支持 PreMemFileChanges，undo_system.cc:568–584 在本次编辑网格步之前放置 skip=true 的内部 MemFile，包含已关联的新物体和独立数据。这里的 pre 指编码次序。undo_system.cc:199–210 在解码局部编辑步前按需要恢复匹配的 MemFile。
- editmesh_undo.cc:1470–1514、1556–1579 另存并恢复编辑网格、目录、活动属性等。只看历史行数或只看编辑几何都不足以证明一起恢复。验收应在正常开启撤销并有足够栈空间时，一次撤销核对未切原件、原选择历史且所有副本消失，一次重做核对原件已切、副本均未切、选择正确。加入两次独立按键和撤销后另起分支。重做通过恢复历史验证，不重放刀具调用。

## 终止与失败

- object_add.cc:5229、5259 等无可复制对象应保留刀具，不凭按键产生撤销。5290 附近缺当前视层 Base、5331 附近集合身份更新告警可能已经关联对象，应按真实 FINISHED 计入，不能把告警当成回滚。
- 若 Esc 保留副本仅放弃预览，退出前从 kcd 读出提交标志，先清理刀具，再对已提交分支返回 FINISHED，其余照旧。统一检查隔离变化、Esc 或空确认、空提交、内部撤销栈耗尽以及空分段（editmesh_knife.cc:4447、4526、4541、4550、4643）。有内部刀线时保留原生局部 Undo，不在存活的 Knife 持有 BMesh 指针时做全局撤销。仅在隔离身份仍满足的普通操作中允许继续切割。
- 若要求 Esc 同时撤销副本，单独返回 CANCELLED 不会回滚任何已写 ID。手工删对象也不能完整恢复集合槽、关系与关联数据。需另行设计完整回滚。WM 强制移除 handler 调用 void cancel（wm_event_system.cc:2405–2420、editmesh_knife.cc:4323–4327），没有正常 FINISHED 收尾。关窗后另窗仍可编辑需单测，不能在关闭工程或更换 Main 的销毁回调无条件 push。

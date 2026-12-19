# 比例修改与软选择

Maya 2026 的 ProportionalModificationTool 将当前工具切到 gPropMod。现有 AxisMeld 入口是 Blender 原生比例编辑开关。这次保留其开关交互，向右侧选项格接入同一套原生参数，明确表示它影响随后变换的权重。不要给同一组设置增加第二套模拟半径或衰减。

## 可见行为

- 物体模式使用 use_proportional_edit_objects。网格、曲线、曲面和晶格编辑使用 use_proportional_edit。原正文在物体模式写了编辑组件的标志，这会导致 B 键和菜单状态不一致。本次让勾选、点击、标题栏和 B 使用同一属性。兼容模式及原生比例编辑菜单仍在。
- Maya 选项格的父行为 maya.common.modify.transformation_tools.proportional_modification_tool，正文 RTC 为 ProportionalModificationTool，选项 RTC 为空。打开只读当前状态，下方嵌入 VIEW3D_PT_proportional_edit 原生控件。操作即时生效，关闭不会还原。连接、投影按 Blender 规则决定可用性。场景单位、投影与半径约束由原生属性处理。
- B 轻按开关，按住后水平左拖调整半径。Curve 和 Lattice 键图也使用现有 view3d.axismeld_soft_selection。曲面和曲线共用 Curve 键图。控制点分支只放开本手势，保留原有键位后备、用户改键、冲突提示及别的视图/编辑器的模式范围。Color Feedback 仍只在支持的网格生效。释放、Esc 和离开视图仍走原先的手势清理。

不向文件保存额外属性，不改原生比例求值，不给菜单、弹窗或手势添加几何撤销步。完成后逐项检查修改域、源视图区、菜单及选项、双向拖动和取消、场景切换与自定义改键。

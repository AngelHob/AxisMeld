# 物体拾取过滤

Maya 2026 的 defaultRunTimeCommands.mel 将 Curve Point 和 Surface Point 同时交给 setSelectMode surfacePoints Components。startup/setSelectMode.mel 区分参数点、编辑点、壳线和等参线。Blender 传统曲线及曲面编辑器暴露控制点，已有 selection.control_points。此处不把 CV、整行 CV 选择或网格边接入那些灰项。

参考 Maya 的 buildMaskSettingMenu.mel、HotboxWestMenu.mel 和 getSelectMode.mel 中的建模预设。在 Select 的扩展菜单与热盒 Blender 扩展 Select 下共享 Object Picking 子菜单。仅物体模式，三项为仅网格、仅曲线和曲面、全部类型。曲线采用传统 Curve（包括 Poly 和 Bézier），曲面为 Surface，不包括毛发 Curves。沿用现有对象类型面板逐项编辑，不增加常驻控件。

按 Blender rna_space_api.cc 和 VIEW3D_PT_object_type_visibility 仅写当前 SpaceView3D 的 show_object_select_*。不改可见性、物体及集合锁、当前选中项、活动物体和模式。筛选影响此后尊重视区类型限制的原生操作，不是物体保护锁，已选物体仍可被修改。预设在目标类别全部不可见时不开放，全部类型始终可用于恢复拾取。

以视区所属 Screen 会话标识及区域、空间身份分别保存启用前和最后写入的完整位组。连续切换预设沿用最初的用户筛选，再点已使用的同一项恢复。遇到外部手改以当前位组为准并作废历史，当前与预设恰巧相同但没有来源时不推断历史。原生视区选项遵循正常布局保存，恢复记录不跨进程。无场景撤销、快捷键、最近重放和脚本输入。

待验包括两个视区不同的自定义筛选、预设间切换与再次点击恢复、外部逐项调整后恢复、不可见目标、已有选择和活动项保持，以及主菜单和热盒状态同步。当前仅开发。

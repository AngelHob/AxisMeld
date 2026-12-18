# 通道盒输入 · 修改器栈

接续 2026-12-19-channel-inputs.md。Maya 2026 的 s_TchannelBoxStrings.rChannelBoxHistoryStr 标注 INPUTS。当前右侧通道盒已显示对象名称、各轴数值、可见性与形状入口。这次只在它们下方添加默认折叠的 Blender 修改器摘要。按当前活动且选中的对象读取 Object.modifiers，同网格不同对象分别跟随各自的修改器栈。空栈不占位，骨骼行和形态键不添加入口。保留现有完整属性和同窗口属性导航，固定状态、活动修改器、其他区域及数据不变。

原生 properties_data_modifier.py 在 PROPERTIES/WINDOW 中调用 layout.template_modifiers()。interface_template_modifiers.cc 会匹配、释放和重建当前区域的整组实例面板，并假定只有一个实例面板组。VIEW_3D/UI 不直接复用这一路径。属性编辑器不再添加相同摘要页，也不逐项激活或承诺自动滚动。

摘要使用原生 layout.panel 和只读 label。折叠时只取首项判空，展开后按栈顺序一次迭代，每 24 项提供下一段折叠头。类型图标复用 Blender 的 ModifierAddMenu，用户命名原文显示。右侧显示 rna_modifier.cc 中 show_viewport、show_render 对应的显示器与相机图标，关闭视区开关时弱化名称。它们只代表两个原生开关。MOD_ui_common.cc 的 is_disabled 需要原生类型回调，Python 的布尔属性无法证明缺失依赖、编辑模式支持或实际求值成功，不能用图标宣称效果已生效。

待验涵盖空栈、同网格不同栈、换选对象、长栈分段、原生视区与渲染开关变化、通道框位置、分离与固定页。当前不执行验证。

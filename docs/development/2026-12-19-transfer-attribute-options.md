# 传递属性值的独立选项

Maya 2026 的 defaultRunTimeCommands.mel 以 performTransferContainer 0 和 1 区分正文与选项。performTransferContainer.mel 支持从通道盒指定属性、值、连接、资产关系等。Blender 原生 UI_OT_copy_to_selected_button 依赖当前 RNA 属性按钮。这里沿用 AxisMeld 正文的物体自定义标量范围和活动物体为源的方向，选项只传递用户明确勾选的值。连接、动画、资产、父级和名称均不复制。

`maya.common.edit.transfer_attribute_values.options` / `TransferAttributeValuesOptions` → `object.transfer_scalar_properties.options` → `axismeld.transfer_attribute_options`，只经 INVOKE_DEFAULT。旧正文及快捷键不变。复用 modeling_common_ops 的选择、公开键及动画判断。对话框显示源、目标、各键类型与将新增该键的目标数，初始全不勾选。只允许本地静态物体，排除注册 RNA 字段、私有与内部名称、非有限数、非标量。已有键要求所有目标的 Python 标量类型完全一致，布尔与整数分开。冲突仅排除该键，不能借此更改不同类型。缺失键沿用原入口的创建语义，不转移 UI 定义。

确认时重新定位来源视区并对照窗口、场景、工作区、视层、活动源、完整目标、可用键、类型和值。任一变化取消。单个 UNDO 操作内只写不同值，写前保存逆操作，异常逐项回退，新建键仅在回退中移除。禁止无确认直接执行和复用旧确认。其它数据块上依赖这些数值的驱动可按原有关系重新求值，不改写其连接。

集中验收覆盖多目标缺键与类型冲突共存、只传一个键、空勾选、选择或值变化、含动画物体、取消与撤销。

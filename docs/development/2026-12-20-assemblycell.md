# 登记现有集合为资产选项

`object.assembly_definition.options` 复用 `axismeld.scene_assembly`，传入 `action='DEFINITION', use_metadata=True`，仍显式确认且不重放。普通登记和放置实例不显示元数据字段。独立命名避免混淆原生 Operator.options。

- 参数格提供描述和作者。每次打开清空两栏，不读取账户、凭据或偏好，不沿用上次内容。留空的字段不写，非空文本按输入值写入原生 AssetMetaData。
- 沿用集合身份、成员层级、嵌套实例和原视区复核，确认前不登记。仅对本次刚创建的资产元数据赋值并回读。失败时清除新标记、恢复原假用户，恢复不完整时保留既有警告及单步撤销。

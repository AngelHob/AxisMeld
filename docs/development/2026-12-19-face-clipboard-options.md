# Mesh > Clipboard Actions 的面属性选项

Maya 2026 的 PolygonsMeshMenu.mel 将三个方格分别交给 PolygonCopyOptions、PolygonPasteOptions 和 PolygonClearClipboardOptions。performPolyCopyPaste.mel 独立处理 shader 和 color。AxisMeld 沿用原有当前文件内的材质会话标识，增加单独的面角颜色快照。正文仍只操作材质，选项可勾选任一项或两项，不操作 UV、系统剪贴板、显示或首选项。文件切换或注销清空两槽。

复制源为纯面模式下一个可见面。颜色读取复用 corner_colors 的活动层与可见性判断，保存有限的原始 RGBA 值。粘贴到现有活动 CORNER 层，要求 BYTE_COLOR 或 FLOAT_COLOR 类型一致、每个目标与源角数相同，从各面第一个原生面角按环顺序对应，不按空间方向猜测，不写共享点色。材质仍要求相同材质身份在目标仅占一槽。两项可来自不同复制操作，未勾选项始终保留。

沿用单用户、本地、非局部视图限制。对话框显示目标和实际可选数据，来源视区、剪贴板、网格、选区、角顺序及可写数据在确认时重取比对。单次最多处理 65536 个面角，过期或所选项无法完整应用就取消。确认粘贴统一通过编辑网格写入面材质索引及角值，不切活动槽，出错恢复原值，成功由一次原生撤销覆盖。复制和清空只改会话状态，不产生工程撤销。

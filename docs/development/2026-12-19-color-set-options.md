# 颜色集与按通道赋色

保留 Mesh Display 的正文。Maya 2026 的 performApplyColor.mel 可指定单个通道，createEmptyColorSet.mel 可选择颜色表示。Blender 的颜色属性固定为四通道，现有 _ColorAction 已提供名称、点或面角、浮点或字节及单色初值。选项不虚构额外存储格式。

- CreateEmptySetOptions 仍默认单色，确认后复用 axismeld.m3_color_add。物体模式有合法活动颜色时可改用 geometry.color_attribute_duplicate，按原层的域和类型复制数据，自动命名并激活。只修改当前本地单用户网格。
- PolygonApplyColorOptions 允许独立勾选 RGBA。物体模式针对活动网格整层。编辑模式按当前单一选择域，点层写选中可见点，面角层从选中点关联的可见角、选中边在可见邻面上的两个端角或选中面的所有可见角中取值。边共用端角只写一次。旧顶点右键方格也走此选项，不依赖正文要求选面的轮询。
- 字节颜色按原生 sRGB 存储值保留未选通道，浮点颜色沿用场景线性值。使用现有场景及来源视区保护。禁用组件独显、多物体编辑和共享网格，弹窗取消不写，确认重取活动属性、模式与选择。粘贴式赋色先保留原值，异常回滚，单次撤销。无 UV、视区显示、材质或首选项改动。

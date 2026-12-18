# 颜色实例共享的可用范围

Maya 2026 的 defaultRunTimeCommands.mel:11862 调用 polyColorShareInstances。scripts/others/polyColorShareInstances.mel:19–38 遍历已选对象，找到第一项可用的逐实例颜色集后，用 polyColorSet 的 shareInstances 调整现有实例的共享关系。没有逐实例集时提示。该操作不创建对象。

Blender 的活动颜色和默认渲染颜色属于 Mesh 数据，见 rna_attribute.cc:1172–1210 与 geometry_attributes.cc:351–356。两个对象共用 Mesh 时天生共享全部色层。同一 Mesh 上没有逐实例颜色集子组。不同 Mesh 改绑数据会连几何和其它属性一起改变，属性传递只复制值。物体颜色或材质也不会建立可编辑的逐实例顶点色关系。

需要新建共享颜色的物体时直接用已有 edit.duplicate_linked，默认 Ctrl+Shift+D。modeling_common.py 调用 object.duplicate(linked=True)，object_add.cc:5196–5202 保留原有物体数据。新件共用网格的全部几何、属性及颜色，变换可独立。若需要错开副本，可用已有特殊复制选项选择实例与位移。需要查看同组用户时沿用 color.select_shared_instances，限有活动颜色的单选网格，按 Mesh 身份选取同视区可选用户，不按名称或颜色值推断。

保留 ShareColorInstances 灰项。把已存在的多选命令映射到链接复制，会在用户只想重组颜色时额外创建一批原位重叠物体。不开第二入口，不改主键或选择，不引入外部实现。延续 2026-12-19-shared-colors.md 的数据边界。本轮只记录设计结论，没有产品源码差异。

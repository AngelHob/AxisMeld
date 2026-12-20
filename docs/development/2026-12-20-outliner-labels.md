# R653 · 大纲专用的隐藏和名称颜色

[Maya 大纲右键](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-77994E64-9574-4E95-9540-B3CA881D96CD.htm)提供仅隐藏树中条目和临时忽略。[对象显示属性](https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Basics/files/GUID-F167E6B0-4071-46A0-AA06-D4B998A314F3.htm)和[大纲显示菜单](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-2EDE871D-ECA9-4D9F-90DF-FCA1FFF492F8.htm)分别控制名称颜色和当前大纲是否采用。Blender 原生有集合色、可见性和对象色。更改这三者会作用于集合、视区或材质。比较了 GitHub 的 [Eterea 工具](https://github.com/Eterea/blender_addons) 和 [顶点颜色工具](https://github.com/oRazeD/VertexColorsPlus)，没有找到可原样复用的原生树逐对象名称及显隐接口。

1. 复用 Blender 的 ID 系统属性、RNA、原生选色、树过滤和样式。每个对象仅在用户实际写入后保存独立设置，所有集合中的同一个对象共用。不写集合、网格数据、视口色或材质，旧文件不迁移。
2. 大纲对象行右键按当前大纲实际选中的对象操作。显示层中的眼睛、物体可选性与渲染可见性都不变。多归属场景下只改明确选中的对象，不递归修改其它物体。可从属性编辑器修改当前查看对象。
3. 大纲“显示”菜单中的“忽略大纲隐藏”和“忽略名称颜色”独立于每个编辑器。临时显示隐藏项不会清除其标记。取消隐藏后可关掉忽略。仍然尊重文字、类型、状态和层级筛选，活动和选中颜色优先于名称颜色。
4. 选项存入大纲已有标志位。只在 AxisMeld 布局的视图层大纲读这些标记，其它编辑器与 Blender 原生布局维持原有显示。

RET-19 / RET-14 后置。重复集合、多大纲独立、过滤父行后的子项、编辑及选择文字、关同步的树选择、属性固定页、链接数据、撤销和文件重开。

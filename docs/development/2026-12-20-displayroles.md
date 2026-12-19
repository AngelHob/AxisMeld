# R202 · 显示 / 隐藏纹理坐标空物体

Maya 2026 的 defaultRunTimeCommands.mel 中 HideTexturePlacements 与 ShowTexturePlacements 对应 place3dTexture。Blender 的 node_shader_tex_coord.cc 通过纹理坐标节点指定物体的逆变换生成 Object 输出。这里仅处理视层物体材质槽中实际连线的坐标空物体。既有 Controllers、Kinematics 与 Smooth Skin Influences 沿用原来的显隐关系。

按材质去重，只在执行和确认时查看顶层节点树。从标记活动的材质输出逆向读取有效、非静音且可用的连接，遇组节点停止。只接受常见纹理的 Vector 输入由 Texture Coordinate 的 Object 输出直接或经 Mapping 与转接点提供的路径。只读 is_active_output，避免调用会整理节点标记的 ntreeShaderOutputNode。不进入组、不解析脚本、不求值材质或猜测纹理在最终像素中的贡献。关系以已分配材质槽为准，不逐面检查槽使用。只取不携带数据、图像和集合实例的普通空物体。多用途空物体仍按整个空物体显隐。

复用 visibility_families 的视图层显隐与 _LayerVisibility。只操作可编辑本地对象，同视图层跨窗口共享；独显或对应类型被屏蔽时拒绝。显示含手动隐藏项，先列出可恢复的名单并重查。保留原生撤销与失败恢复，不改属性连接、材质、集合、渲染或纹理数据。沿用 Display 下原有两行，拍屏及视区类型菜单不变。

后续关注直接连线、转接与映射、未连接及静音、其它坐标端口、嵌套组、集合实例、共享材质、显示确认期间改连线和撤销。

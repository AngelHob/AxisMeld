# R395 四边形绘制与追加多边形的独立入口

保持原有 Ctrl+Shift+Q 及个人改键的命令身份。工具名称与工具注册 ID 由 modeling_tool_entries 共享，选项格沿用右侧工具设置，菜单与标记菜单不再把两种操作合并为一条工具命令。

| 入口 | 编辑网格 | 已选物体或右键捕获 | 目标工具 |
| --- | --- | --- | --- |
| QuadDrawTool、物体伴随列表 Quad Draw | tool.mesh_poly_build | tool.object_mesh_poly_build | builtin.axismeld_quad_draw |
| AppendToPolygonTool、物体环东侧 Append | tool.mesh_append | tool.object_mesh_append | builtin.poly_build |

方格分别为 tool.mesh_poly_build.options 和 tool.mesh_append.options，后者独占 AppendToPolygonToolOptions。空选快捷键和创建菜单沿用 tool.empty_poly_build 与选项，仍在游标创建独立空网格、检查模式与工具、失败恢复，不从空选普通正文创建。工具激活不主动生成拓扑，不新建对称面。

四边形绘制仅允许单个本地可编辑、无库覆盖、无形态键且网格数据单用户的目标。物体模式沿用完整选择及捕获身份判断，切模式前与进入编辑后复核。保留局部视图及已有修改器。多物体和其他不适用目标继续通过独立的原生 Poly Build 入口。C++ 授权、注册工具和工具包图标由主线接入。

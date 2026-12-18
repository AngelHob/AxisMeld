# 文件菜单的导出选中项

File → Export Selection 在参考菜单已有独立行。保留 Export All 的 Blender 动态导出菜单和扩展注册，不改变格式、导出器、选择内容或场景。空格热盒和顶部菜单的导出选中项打开同一原生子菜单。只在物体模式选有物体时启用，面或点选区不冒充可单独导出的网格。热盒释放时复核场景、视层及选中物体，变化后取消。

按本仓库各导出器实际 RNA 参数预勾选，用户仍在原生文件选择器选择路径、调整参数并确认写入。

- io_obj.cc、io_ply_ops.cc、io_stl_ops.cc 启用 export_selected_objects。io_alembic.cc 使用 selected。io_usd.cc 使用 selected_objects_only。STL 关闭按物体批处理。清空本次调用的 collection。层级、材质、实例、可见性与父物体等依然由各原生导出器处理，不能承诺文件中只有选中的节点。
- 启用的内置 FBX 使用 use_selection、关闭集合限定和批处理。glTF 使用 use_selection 和 use_active_scene。io_scene_gltf2 在 invoke 会回读工程的 glTF2ExportSettings。若已有这项配置，此处提示从导出全部进入检查选择范围，不读写覆盖工程设置。
- 只列出运行时已注册且具备所需参数的固定格式。保持原生 check_existing。导出全部继续提供其余全部格式。选项框仍独立，未选格式时不存在一种通用参数。不得从热盒或配置下发任意导出命令。

集中验收时以隔离物体对照实际导出内容。另查空选、编辑模式、切换选择后释放、已有 glTF 设置、FBX 批次、取消和原导出全部入口。Maya 与 Max 文件交换留到后续。

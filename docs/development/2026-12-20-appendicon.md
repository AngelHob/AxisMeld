# R416 附加到多边形工具图标

沿用 release/datafiles/axismeld_component_icons.py 的 Icon 生成原生 VCO 0 几何。左边窄灰蓝四边面表示原有表面，右边向外伸展的蓝色五边面与它共用一条接近竖直的橙色粗边。橙色端点强调起始边，外缘三枚浅青落点提示继续接点。深色描边隔开两块填色，省去文字和额外光标。图形与 Quad Draw 的单张绿色四边面、独立橙色落点分开。

在 source/blender/editors/datafiles/CMakeLists.txt 已有 AxisMeld 资源段追加 ops.mesh.axismeld_append。ToolDef 的 builtin.axismeld_append 和建模工具包中 tool.mesh_append 均需明确引用该图标名。保留 builtin.poly_build 的 ops.mesh.polybuild_hover 和原生预选组件。图标加载仅共用工具系统的资源设施。

在 release/datafiles 目录执行 python -B -c "from axismeld_component_icons import append_polygon; append_polygon()" 只会重建本图标。完整生成器同时保留其余图标入口。

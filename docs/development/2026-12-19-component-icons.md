# 连接与折痕工具图标

沿用 release/datafiles/blender_icons_geom.py 的 VCO 版本 0 资源格式，坐标从左下起算，范围 255 × 255，零起点。先写全部逆时针三角形坐标，再按相同顺序写各顶点的 sRGB RGBA 字节。仅用标准库直接描述几何，颜色沿用目标焊接图标的银灰和亮橙。不依赖外部图像、宿主、字体或插件。

连接图标以一条贯穿两张四边面的橙色折线和三个等径切点强调连续切割。折痕图标用两块明暗分明的折面和紫红色斜脊，三个逐渐增大的权重点表示强度变化。小尺寸下通过轮廓、方向和点大小区分。

用 python -I -B release/datafiles/axismeld_component_icons.py 只生成 icons 下的 ops.mesh.axismeld_connect.dat 和 ops.mesh.axismeld_crease.dat。与目标焊接相同，两个资源名应列在 source/blender/editors/datafiles/CMakeLists.txt 的自动生成块之外。工具定义直接引用无扩展名的名称。

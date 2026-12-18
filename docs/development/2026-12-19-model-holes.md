# 两面开孔副本与细分洞的边界

Maya 2026 defaultRunTimeCommands.mel 9297 的 MakeHoleTool 启动 polyMergeFacetContext，先点承载面，再点轮廓面确认。Blender bmesh_class.hh 默认未启用 USE_BMESH_HOLES。适配命令 mesh.make_hole_copy 仅使用单个编辑网格已选择的两张严格内含的平面多边形，不以顺序猜测。输出是这两张面之间的独立三角网格片，有两条真实开口边界；不声称等同于 Maya 的带内环单面、点击工具、整物体副本或体积布尔。保留既有布尔 Hole Punch。只接主行，保留原选项格灰项。

- 限面模式、非局部视图、可写可见集合。仅取编辑笼，跳过求值流程，拒绝修改器、形态键、退化变换、隐藏、共点和两环总计超过 1024 点。对话框支持按外面法向偏移世界距离，执行前再比对来源、选择和几何。
- 用外环法线建立单位二维基，在相对尺度检验平面误差（最多 1e-6）。mathutils.geometry.delaunay_2d_cdt 使用两组闭合边约束及奇偶孔规则。以本树 BLI_delaunay_2d.hh 枚举和 mathutils_geometry.cc:1963 的直接转换为准，CDT_INSIDE_WITH_HOLES 序号为 2，Python 内嵌说明未同步。拒绝引入或合并点、错向或缺边、退化三角形、三角数和外减内面积不符。三角顶点用输入身份回取，不用剖分结果替换坐标。
- 新结果默认禁用渲染，零偏移时与原面重叠。只构造新几何，原对象、材质、属性、选择、编辑历史不写入。失败清理新增 ID，成功单步撤销。待统一验收内外反序、斜面、凹轮廓、法向偏移、相交相切、分离、非共面、取消和撤销。

PolyAssignSubdivHole 由 performPolyHoleFace.mel:159–161 写 polyHole -assignHole，保留几何并控制不可见面。ToggleHoleFaces 由 defaultRunTimeCommands.mel:5525 调 invisibleFaces 显示。编辑模式隐藏与删除都不能同时满足这些约束。两项继续未接。

外部方案仅查阅。[earcut.hpp](https://github.com/mapbox/earcut.hpp) 为 ISC，输出同样是三角形，无需增加依赖。[OpenSubdiv TopologyDescriptor](https://github.com/PixarAnimationStudios/OpenSubdiv/blob/dev/opensubdiv/far/topologyDescriptor.h) 提供 holeIndices，[许可](https://github.com/PixarAnimationStudios/OpenSubdiv/blob/dev/LICENSE.txt) 为 Tomorrow Open Source Technology License 1.0。本树没有对应的可写洞标记与独立显示通路，单引数据结构不能补齐求值与绘制。本次不引入第三方代码。

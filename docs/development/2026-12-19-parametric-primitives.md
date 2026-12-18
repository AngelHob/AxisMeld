# 多边形超椭圆

本机 Maya 2026 的 defaultRunTimeCommands.mel 和 performPolySuperShape.mel 将三个基本体交给 polySuperShape。按 [Autodesk 参数说明](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-EEF70E46-D226-4020-AF9E-44175C5E3838) 仅适配 Super Ellipse 的单圈闭合情形。半径默认 1，每象限水平、竖直各 16 段，两指数默认 1，水平默认跟随竖直。以 Blender Z 为极轴，水平 4H、南北极间 2V 段，H、V 限 1 到 64，指数限 0.1 到 5，避免零指数退化。初始形状为球，选项中减小指数可向圆角立方体过渡。无随机、插入历史、多圈、偏移或材质。没有声称拓扑编号与 Maya 一致。

复用 Blender 原生 BMesh 单位球的环与两极，并按标准超椭球的有符号幂映射经纬截面。经纬角恢复为整分度，轴线处精确归零，避免小指数放大极点浮差。数学参考为 Blender 官方归档 [Add Mesh Extra Objects 超环面](https://github.com/blender/blender-addons/blob/main/add_mesh_extra_objects/add_mesh_supertoroid.py) 的有符号幂截面（GPL-2.0-or-later），只参考数学思路，不复制插件或引入依赖。Spherical Harmonics 的四对频率参数以及 Ultra 的十六参数缺少确定公式，不能用球谐轨道、超环面或任意变形替代，保留灰项。

共用 axismeld.m3_polygon_extra 的对象模式、选项来源核验、几何检查、发布与撤销。新增枚举附在原末尾，应用命令 mesh.create_super_ellipse 及 .options。映射 Maya 的 CreatePolygonSuperEllipse 和 CreatePolygonSuperEllipseOptions，右键复用 context.create_menu.super_ellipse 及其选项。沿用游标创建，不改变交互拖放。
待验默认 1986 点、2048 面，指数独立和镜像、最小和最大分段、接缝、两极、正体积、菜单及热盒、右键选项、取消和单步撤销。

# Create → Construction Plane

Maya 2026 的 performCreateConstructionPlane.mel 通过大小和三个极轴调用 plane，初值 24 和第一轴。AxisMeld 取世界 XY、YZ、XZ，默认 XY，边长按 Blender 本地单位，中心沿用 3D 游标。主命令用默认值，选项格本次生效。复用现有 polygon_extras 对话框、场景和源窗检查、BMesh create_grid、原子链接与单次撤销。菜单和热盒通过同一行 ID 与命令身份解析选项。

这是名为 Construction Plane 的独立可编辑网格，固定 12×12 格，随场景保存，能被选择、编辑和导出。新物体链接前设置 hide_render，默认排除最终渲染。保留实体表面并显示名称与网格边，叠加层关闭时仍有实体，可能遮挡后方物体。不能使用纯 WIRE，transform_snap.cc 使用 SNAP_OCCLUSION_AS_SEEM，transform_snap_object.cc 的射线会跳过 WIRE。没有新材质、脚本属性、独立对象类型或无限工作平面。用户仍能手动改回渲染。

仅物体模式。选中新建物体，不改原有物体数据或吸附。用户可在该视图主动 Make Live，再移动其他选择，此时适用既有静态单用户网格规则。拒绝局部视图、受限集合和不可见目标，共用集合跨场景时撤回创建。普通多边形平面不改变。

待验主菜单及热盒默认创建、各轴尺寸、取消和更改来源后确认，单步撤销重做、同名已有对象、移动吸附、渲染排除与普通平面对照。

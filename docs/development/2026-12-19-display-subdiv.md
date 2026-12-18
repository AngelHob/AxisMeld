# 多边形平滑预览、代理和旧式细分曲面 · 2026-12-19

本批保留八个灰项。现有 1、2、3 和同源预览菜单继续独立工作。没有新增命令、快捷键或修改器写入。

## 三类操作

1. 多边形平滑预览。已有 2026-12-19-smooth-key.md 和 smooth-display.md 说明 Maya 的 polygonObject 三态。scripts/modules/axismeld/smooth_display.py 第 41–60、84–108 行只管理当前会话有确切签名的单物体预览，等级为 2，渲染关闭。编辑态的笼和结果仍属于同一个对象。
2. 代理切换。Maya 2026 scripts/startup/defaultRunTimeCommands.mel 第 5830–5845 行将 SmoothingDisplayToggle、SmoothingDisplayShowBoth 分别送入 smoothingDisplayToggle 1、0。scripts/others/smoothingDisplayToggle.mel 第 186–209 行查找 polySmoothProxy、polyToSubdiv 或 nurbsToSubdiv 的连接，前面的 changeSubdivDisplay 和 changeSmoothProxyDisplay 在有明确配对的形状之间调整显示。不能以单物体的 show_on_cage 充当成对代理。不能按名称、相邻顺序、共享网格或修改器类型猜配对。
3. 旧式细分曲面。defaultRunTimeCommands.mel 第 4576–4581、4863–4868 行将 HideSubdivSurfaces、ShowSubdivSurfaces 路由至 hideShow -subdiv。第 5767–5824 行对应 SubdivSmoothnessHull、Rough、Medium、Fine。四个 performSubdivDisplaySmoothness*.mel 第 291、297 行分别送入 subdivDisplaySmoothness -s 0、1、2、3，作用于选中或全部旧式细分曲面。

## Blender 边界

source/blender/makesdna/DNA_object_types.h 第 99 行起的原生物体类型没有旧式 Subdiv。SURFACE 是传统曲面，带 SUBSURF 的网格仍为 MESH。隐藏任一类型或按修改器过滤都会波及无关对象。scripts/startup/bl_operators/object.py 第 220 行起的 object.subdivision_set 会改当前修改器等级，默认也允许新建修改器。即使关闭 ensure_modifier，在已有 MULTIRES 上请求更高绝对等级仍可能触发 multires_subdivide。该路径不满足仅显示和不接管用户修改器的约束。

只有将来具备可独立识别的真实代理连接或旧式曲面类型时再考虑接入。此次仅按本机脚本和源码判断，未运行宿主或测试。

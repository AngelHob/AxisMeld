# 曲面编辑时仅显示控制笼

沿用 no-geometry.md 对通用 HideObjectGeometry 的保灰结论。Maya toggle -geometry 的一个常用场景是留下 CV 编辑。仅为单个传统 NURBS 曲面编辑视区提供“仅显示曲面控制笼”和“恢复曲面几何”，不改物体显示模式，不把旧 ShowObjectGeometry 写 SOLID 的行为当成恢复。菜单可按编辑态接这一对操作，或只放一个可勾选切换项。

## 既有边界

displist.cc 的 BKE_displist_make_curveTypes 通过 geometry_set_eval 返回曲面，object_dupli.cc 的 make_duplis_geometry_set_impl 为曲面生成单独 Mesh。draw_context.cc 的 foreach_obref_in_scene 在原物体之后才提交这些副项。overlay_curve.hh 的 edit_object_sync_legacy 独立提交原曲面的笼和点。故只抑制该编辑物体的求值几何副项，叠加仅保留原生编辑元素，不改渲染引擎、求值、选择算法或几何。只支持普通交互视图、同视区深度及拾取，屏蔽视窗出图、XR、最终渲染、离屏模式。用现有 draw 层的工作台会话变化信号让静止画面失效，普通独显会话为正数，控制笼专用值为负，不写实际会话。

吸附的 data_for_snap 及 object_duplilist 是两条路径。前者只向本视区提供编辑曲面，后者不再枚举同一物体的求值几何。保留 snapCurve 对可见控制点的处理。没有来源视图的查询不推断来源。其它物体和视区均不更改。

## 范围与恢复

仅 Maya 工作区和预设、实体或线框、叠加与笼线及 CV 打开、单窗口区域的一个独立 View3D、无局部视图。单片可编辑本地普通曲面，无实例、修改器、形态键、动画、父子驱动、共享数据。开启时要求仅一个编辑对象。原选择和已有隐藏点不动。使用既有 ViewCache 存临时身份，校验场景、窗口、工作区、屏幕、视层、区域、编辑会话、物体与数据；编辑退出、撤销、区域离开、条件变化或预设不匹配清除。关闭为同项切换或专用恢复命令，无模态、不拦截 Esc，不改撤销栈、不保存到工程。

留待统一验收：静止视角和线框下切换、旁窗保持实体、可选 CV 与遮挡深度、面吸附穿过、视窗出图完整、离开编辑态再进和撤销不复活、预设切换、编辑另一物体、其他工具 Esc 独立。当前仅开发。

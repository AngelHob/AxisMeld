# Display · Object Display · No Geometry

本轮保留灰项。Maya 2026 的 startup/defaultRunTimeCommands.mel 第 5148–5161 行用 toggle -state on/off -geometry 成对开关几何。Autodesk 的 [Display 菜单](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-0657DA41-332E-4F3C-BDAE-4A9AD8CA2553) 明确以隐藏几何后仍可显示 CV 为例。选择手柄和轴线另有各自开关。本项目还要求只作用当前视区、保留拾取、能恢复原显示方式。

## 为何不能直接接线

- blenkernel/intern/object.cc 的 BKE_object_visibility（2063–2098）只对实例发射器或粒子宿主读取实例自身显示位。普通网格没有这个入口，已有实例也会跨视区受影响。不能为显示目的开启实例化或更改发射器。
- draw/intern/draw_context.cc 的 foreach_obref_in_scene（1016–1035）会将被跳过的对象整体排除。overlay_instance.cc 的 Instance::object_sync 同时负责组件、轴线及原点等内容。只在 workbench_engine.cc 拦截实体也会遗漏线框、轮廓、拾取和其他着色模式。transform_snap_object.cc 第 583 行仍按 Base 可见性吸附，单改绘制可能让鼠标命中不可见表面。
- editors/space_view3d/view3d_draw.cc 的 selection_handles_draw_or_pick（1789 起）依赖 BASE_SELECTABLE，且仅 Q 选择工具、叠加打开、非导航时可用。四个候选位置都被遮挡就没有十字。视层隐藏与本地视图排除都会破坏这个前提。该手柄不能承担唯一恢复入口。
- scripts/modules/axismeld/modeling_common.py 第 814 行的 ShowObjectGeometry 当前写 SOLID。应用它会改变原有 Wire、Bounds 等属性，不能还原单独隐藏前的状态。GitHub 针对只隐藏几何并保留选择手柄与控制点的检索未找到可直接复用的轻量实现，未引入第三方依赖。

现有 display.bounds、display.wire、display.solid、display.local_axes 和 display.selection_handles 各保留原义，不增加同义按钮。后续若开放绘制改造，应区分几何与辅助元素提交，单独处理面拾取和吸附，并支持空选清空当前视区遮罩。当前不改产品代码。

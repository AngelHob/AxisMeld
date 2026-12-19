# 热盒 Lighting 关闭场景灯光

基线 5cb16515a5d。Maya 2026 scripts/others/createModelPanelMenu.mel 2780–2812 的 Use No Lights 在当前 modelEditor 设置 displayLights none，和 flat、default、active、all 互斥。保留原始参考行 maya.pane.lighting.use_no_lights，实际标题“禁用场景灯光”，提示环境照明和自发光不变。只对现有材质预览、EEVEE 或 Cycles 渲染视区提供操作，不宣称黑场。

* 与 view.scene_lights 共用 viewport_actions._scene_lights，分别明确写入 False / True，重复操作不反转。两行从同一个实际 RNA 布尔值回读互斥 radio。保留 6 切模式、7 开灯和顶部 Lighting 双向开关。无新快捷键，无场景写入或数据撤销。
* 本项保留 Blender 的世界、环境、发光材质及灯光物体，另一种着色模式和其它 View3D 的开关不变。原生 Lighting Settings 仍可调整其它选项。参考 eevee_instance.hh 的 V3D_SHADING_SCENE_LIGHTS、V3D_SHADING_SCENE_LIGHTS_RENDER 和 intern/cycles/blender/viewport.cpp。
* 同 MEL 2443–2455 的 smoothShaded/flatShaded + activeOnly 要求选中物体与其余物体采用不同显示路径，现有 Workbench 的 Flat Shade All 实现不具备该开关。选中物体执行 shade_flat / shade_smooth 会修改网格。Bounding Box 继续沿用 viewport-bounds 的结论。Use Selected Lights 无本地选灯开关，Two Sided Lighting 不等于背面剔除。保留这些灰项。

待集中验收仅核对当前窗的 radio 和 RNA 状态、实命令幂等与不可用模式，避免重复原数字键或照明渲染测试。

# 主视窗场景灯光与热盒

基线 e4995492e88。2026-12-15 视窗设计保留真实原生着色按钮。space_axismeld_view.py:910–925 已由 Lighting 菜单直接双向控制当前视窗，:958 是原生着色模式选择器，均不需要新按钮。热盒 maya.pane.lighting.use_all_lights 为 radio，捕获的命令名 DisplayLight 只作来源。使用固定路径映射 view.scene_lights，不运行命令字符串。

仅在已有材质预览读取并启用 use_scene_lights，在已有 EEVEE / Cycles 渲染视图读取并启用 use_scene_lights_render。依据为 eevee_instance.hh:350 和 intern/cycles/blender/viewport.cpp:46。点亮后再点仍亮，不翻转，不改另一模式。关闭沿用 Lighting 的同一原生开关。保留其他引擎原生界面，热盒不假定第三方渲染器、Workbench 或实体模式具有同等灯光能力。不改 Scene World、场景、灯光物体、模式、引擎或首选项。现有视图可因设置改变正常重绘。不把关闭灯光当作恢复默认照明。

视窗数字键见[着色快捷键](2026-12-18-shading-keys.md)。按 7 与热盒命令共用同一个场景灯光标志。

实测材质预览的灯光单选状态与按键一致，启用后重复点选不会关闭灯光。实体模式拒绝激活场景光。切换已渲染视窗及多窗组合归 L03。

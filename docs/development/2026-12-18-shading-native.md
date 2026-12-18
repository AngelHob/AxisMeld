# 当前视窗的关节透显与景深

Maya 2026 的 createModelPanelMenu.mel:2478、2549、2566、2578 在 modelEditor 上切换和读取 jointXray、depthOfFieldPreview。保留捕获的 Shading 两个复选行及中文，不改 X-Ray、摄影机数据、骨骼、渲染器或快捷键。

- X-Ray Joints 复用 View3DOverlay.show_xray_bone。仅在姿态模式、骨骼及叠加显示已开启时切换，原生骨骼透显也影响姿态拾取优先级。物体自身的 In Front 仍独立生效。overlay_armature.hh 的 is_pose_mode 和 space_view3d.py 的 VIEW3D_PT_overlay_bones 表明编辑骨架的线框透明度不具备同样含义。权重绘制不在现有主热盒覆盖范围。
- Depth of Field 复用 View3DShading.use_dof。按 workbench_state.cc:129、176、260，仅 Solid 相机视图、当前摄影机已有景深、无半透明透显时开放。四分区不猜来源。不切相机、不改焦距和光圈，不触发渲染。
- 视窗 Shading 菜单捕获当前区域并复用 menubar_runtime 的可用性、状态与执行复查，热盒使用同一 viewport_actions。禁用时仍显示原生布尔值，勾选表示该开关状态，不保证当前画面能看到效果。旧面板、快捷键和原生弹出设置原样保留。

建议定向验证两个不同视区：左侧姿态模式切换后原生骨骼面板、菜单、热盒同值，普通 X-Ray 与右侧不变。换编辑骨架拒绝。Solid 相机已有景深时切换，透明透显、自由视图或关闭摄影机景深后拒绝，摄影机设置与引擎始终不变。

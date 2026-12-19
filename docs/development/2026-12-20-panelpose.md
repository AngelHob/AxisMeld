# Windows 中的骨架姿态资产

Maya 2026 startup/WindowMenu.mel 第 583 行调用 PoseEditor，startup/defaultRunTimeCommands.mel 第 6799 行打开 posePanel，others/createPosePanelMenu.mel 第 69 至 83 行包含姿态插值器的导入和导出。Blender 随附的 Pose Library 以 Action 资产保存姿态。此入口只对应骨架姿态的浏览、应用和编辑，不提供 Maya 姿态插值器或驱动形变，不重用姿态骨骼选择集，不接 Deform 同名项。

保留 Windows → Animation Editors 原有 pose_editor 行及 PoseEditor 身份，显示“骨架姿态资产…”。window.pose_assets 走 OBJECT_WINDOWS 的原视区上下文和热盒释放后复核。仅限已处于姿态模式的活动骨架，按窗口、工作区、视区、场景、视图层、骨架物体和数据识别来源。宿主缺少已注册的 VIEW3D_AST_pose_library 时说明需要姿态库，不触发启用或安装。

复用 scripts/addons_core/pose_library/gui.py 的 VIEW3D_AST_pose_library，通过 wm.call_asset_shelf_popover 在原视区打开临时资产架。激活和右键菜单均由 Blender 提供，具体操作沿用原生可编辑性、选择和撤销语义。打开不自动应用姿态或创建资产，不切换模式、不替换现有区域、不修改常驻资产架显隐。原生打开回传 INTERFACE 时仅结束外层菜单动作。面板别名可在释放后调用同一 target、available 和 run。

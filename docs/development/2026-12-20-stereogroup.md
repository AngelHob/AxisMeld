# 近中远立体摄影机组

Maya 2026 的 scripts/startup/defaultRunTimeCommands.mel 第 25559 行调用 maya.app.stereo.cameraSetTool.createIt。Python/Lib/site-packages/maya/app/stereo/cameraSetTool.py 提供可编辑模板，multiRig.py 第 80 行定义 Near、Mid、Far 层，在 cameraSet 里组织多套立体机架和物体集。本入口只对应近中远三个深度共用机位的工作流，便于分别观察不同会聚平面。Blender 使用三台独立的原生透视立体摄影机和一个共用 Empty，不创建 Maya 摄影机集，不做分层可见性、模板保存或自动合成。

在顶栏与空格热盒原有空 RTC 行 maya.common.create.cameras.multi_stereo_rig 绑定 create.multi_stereo_rig，沿用立体机的固定行授权、松键回来源和确认框。普通立体机和面板单机入口保持原参数。多机位于游标并沿当前视图方向，父级承载位置和朝向，子级局部变换为单位。采用原生离轴会聚与中心枢轴，共用初始焦距和双眼间距，三段距离必须严格递增。创建后各机独立编辑。

仅限原有 Stereo 3D 工程和符合 create_camera._allowed(context, True) 的视区。确认时重查原始模式、集合、选区、镜头和视区身份，松键过程中也不接受替换来源。写入后仅对新建对象检查可见及可选择。失败按子级、父级、无用户数据顺序清理本次分配，成功为一次撤销。保留原选择、视图、活动相机与输出配置。用户在大纲单独选择子机并按需观察，不自动切镜。

# 当前视区空选时的聚焦

本机 Maya 2026 的 hotkeySetup.mel 第 265 行、defaultRunTimeCommands.mel 第 20060 行将 F 送至 fitPanel -selectedNoChildren。others/fitPanel.mel 第 54–70 行对空选使用 viewFit，过滤视区传入当前面板。[Autodesk viewFit](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/viewFit.html) 说明空选时对场景取景，排除灯、相机等。RC6 中仅活动而未选中的物体和网格编辑空选都没有原生选择包围盒，原生 view_selected 返回成功而不移动视图。

仅在 AxisMeld 的 view.focus_selected 中请求原生隐藏、默认关闭且不记忆的空选回退。保持现有键图、个人禁用和改绑、单视区派发。物体或网格编辑模式下先使用原生选择范围。有选区时保持原来取景，空选时复用当前视区可见范围，遵循 Local View、集合、类型、角色和剪裁过滤，排除相机、灯光、光照探头和扬声器。沿用原生物体包围盒，编辑模式隐藏点和额外绘制遮罩不能保证按逐点可见性裁切。无有效范围时保持原位。不改选择、模式或锁定相机，不重置游标与物体视图锁定。普通 Blender 操作、雕刻、全视区和含子级命令保持原状。

验证默认、禁用、改绑键图。实机对照原生 view_selected 与 AxisMeld F，在 W 工具、平移后、局部视图、四视图、物体仅活动与完全空选、网格空选及单点、远处灯光相机、锁定摄影机条件下检查中心、距离、隔离、模式和选择。

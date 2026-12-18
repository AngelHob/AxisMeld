# 变形控制空物体的视层显隐与曲线变形目标选择

本机 Maya 2026 startup/defaultRunTimeCommands.mel 的 1774、4637–4674、4765、4924–4960、5051 行分别是选择 wire 节点和 hideShow 的 clusters、wraps、deformers、nonlinears、posMarker。这些操作与 HideDeformingGeometry 区分。保留已有变形几何、晶格和物体类型显示命令。

|Maya|适配范围|
|---|---|
|Hide/ShowClusters|Hook.object，排除骨骼子目标|
|Hide/ShowNonlinears|Simple Deform.origin、Wave.start_position_object|
|Hide/ShowDeformers|上述两组控制空物体的去重并集|
|SelectAllWires|沿用 DeleteAllWires 对 Curve 修改器的适配，选择当前视区可选的曲线变形目标，沿用 SelectAllClusters 的选择与活动对象规则。Blender 没有可单独选择的 Maya wire 节点。|
|Hide/ShowWrapInfluences、Hide/ShowMarkers|保灰。Surface/Mesh Deform 目标可以是另一件被变形的模型。posMarker 没有单独类型，不使用空物体名称、显示样式或时间标记猜测。|

目标只从当前视层物体的修改器引用取得，包含暂停的修改器。显隐要求本地可编辑的普通空物体，排除图片、实例、全局禁用和其他视层。仅改变当前 ViewLayer 的 Base 隐藏位，其他使用同一视层的视窗同步。拒绝局部视图及本地集合过滤。显示仅处理仍有控制引用和有效集合可见路径的局部隐藏目标，沿用构建平面的分页确认和回滚，明确包括手动隐藏的控制器。变更后可原生撤销，无场景标记或新增持久状态。选择目标仅改选择，不写几何、堆栈和显示开关。

GitHub 调研了 [Blender 工作流工具](https://github.com/5hyuns/maya-workflow-kit-for-blender) 和 [影像重建工具](https://github.com/nightgryphon/Blender_Photo_Reconstruction_Tools)，未找到可证明 Maya 位置标记身份或区分普通变形模型的轻量映射，不引入外部代码。

待验同一空物体跨修改器去重、禁选及隐藏集合、图片与实例、目标重定向和取消确认、同场景双视层、可选与不可选曲线、撤销及原构建平面回归。尚未运行、编译或验证。

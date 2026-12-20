# 视图层和渲染通道

本机 Maya 2026 scripts/startup/WindowMenu.mel 的 RenderPassSetEditor 位于 Windows → Relationship Editors。Blender 由活动视图层和渲染引擎决定通道。在这个位置打开“视图层与渲染通道”，沿用 scripts/startup/bl_ui/properties_view_layer.py 和 intern/cycles/blender/addon/ui.py 中当前引擎提供的原生设置。

采用当前视窗临时面板。明确写出活动视图层和引擎，数据通道直接显示，其余类别按引擎提供紧凑的原生弹层。Workbench 只含数据，EEVEE 还有光照、Cryptomatte 和着色器 AOV，Cycles 增加灯光组。直接使用 Blender 的控件及禁用条件，AOV 和灯光组沿用原生操作。找不到对应面板时不回退到其他引擎。

从菜单到释放之间核对工作区和视区、场景、视图层、渲染引擎。仅可编辑本地场景。渲染中不打开。打开和关闭不切换引擎、不启动渲染、不添加通道、不写入输出设置。修改原生属性即时生效，面板不承诺事务回退，不创建额外的 Maya 节点或通道组。

待集中验证 RET-02 / BI-H01，覆盖 Workbench、EEVEE、Cycles、第三方引擎、运动模糊和矢量通道、不同视图层、AOV 同名和失效来源。

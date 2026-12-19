# 网格显示 → 颜色集编辑器

Maya 2026 defaultRunTimeCommands.mel 的 OpenColorSetEditor 调用 colorSetEditor。AssignNewSet 与 EditAssignedSet 实际操作 vertexBakeSet 及其属性编辑器。SetCMC 和 SetMBS 选择材质通道和材质混合方式。后三类均保持灰项，不借用颜色层、着色模式或渲染开关代替。

现有顶栏和热盒 OpenColorSetEditor 绑定 color.attribute_active，只搜索活动属性，空目录无法进入。把原行绑定到 color.attribute_editor，与物体右键 context.color_editor 共用已有单用户保护及 VIEW3D_PT_slots_color_attributes。允许从空列表添加，显示原生颜色属性列表、活动项、渲染项和原生上下文菜单。保留原搜索命令、物体右键颜色集选择和 Blender 扩展入口。热盒松开后核对来源视图、场景、视层、活动物体和网格身份再打开。

仅物体模式、已选可见的本地可编辑单用户网格、单场景。共享、链接及库覆盖仍按 Blender 数据属性 → 颜色属性原生规则管理。弹层本身不写数据或产生撤销，内部控件各用原生撤销。无需逐实例颜色或额外属性。

待验空列表新建、活动与渲染色分离、右键搜索、链接和共享保护、热盒松开期间更换目标。

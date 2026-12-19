# Shift+T 指定新材质

Maya 2026 startup/hotkeySetup.mel 739 的大写 T 经 namedCommandSetup.mel 1902–1904 调用 defaultRunTimeCommands.mel 18905–18909 的 AssignNewMaterial，先打开材质选择器。AxisMeld 已在物体右键提供普通新建和七种表面节点预设。物体模式沿用原指派目标。编辑态按[面材质指派](2026-12-20-facematerial.md)只处理选中的可见面。两者均不切换编辑模式。

material.assign_new 走 interaction_keys.VIEW_FALLBACKS，与现有严格让位、用户改键、禁用和旧配置保护共用。仅在 Maya 的 3D 视图区窗口，使用物体和网格编辑可用的 3D 视图键图，不动其它编辑器、默认 Blender 预设、插件或当前模态。声明 AssignNewMaterial 别名。键盘入口不扩大右键命令目录。

复用 context_assign_material 原对话框和批量回退。EEVEE 与 Cycles 允许在同一表面列表中选默认原理化及原表面预设。其他引擎只开现有普通新建。保留右键两种操作及各自默认值。选择和命名阶段不创建数据，确认时继续复核目标、面索引、材质槽及预设引擎。仅确认后给符合原条件的全部选中网格所有面指定同一份新材质，保留既有槽位。

后续关注 ESC、默认和自选表面、切换引擎或选择、共享数据、编辑态无合格选择时放行、按住重复、改键和禁用。

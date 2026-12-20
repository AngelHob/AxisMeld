# R761 共享与独立化蜡笔活动槽材质

本机 Maya 2026 defaultRunTimeCommands.mel 的 ShareOneBrush 和 RemoveBrushSharing 分别调用 paintEffects/useSameBrush.mel 与 unShareBrush.mel。前者取主选择项的笔刷引用，后者拆开共用引用。Blender 蜡笔已绘笔画的外观由材质槽控制。此处明确按物体活动槽共享材质，不改笔刷资产、历史或笔画的 material_index。已有 stroke_style 仍负责编辑模式选中笔画换槽。

在物体模式选择可见可选的本地蜡笔物体。共享以活动物体为源，把其它不同的活动槽指向其材质。独立化为每个已共享活动槽创建自己的 Material.copy，GP 风格与渐变由 material.cc 的原生复制处理，图像等外部数据仍可共享。无变化的槽跳过。按 rna_object.cc 的 MaterialSlot.material 保留 DATA / OBJECT 归属。数据槽写入要求单用户数据，物体槽只改本物体。拒绝链接、受保护材质、锁定或隐藏层、跨场景或实例使用等高风险情形。

确认页按物体列原材质、槽及归属，说明所有图层和帧都受影响。按材质累计失去的真实用户数，最后一个用户将离开时在替换前显式加伪用户。操作前复核视区、选择、活动槽及原始引用，单次撤销。失败逆序恢复槽，恢复伪用户并清理本次无用户的新材质，若无法完整恢复则保留撤销。热盒松开前只保留标量快照，弹窗确认前不写入。

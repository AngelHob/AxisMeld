# 物体脚本表达式驱动清单

Maya 2026 的 defaultRunTimeCommands.mel 使用 performDeleteExpressions 和 delete -all -expressions。performDeleteExpressions.mel 还有层级、形状、控制点等扩展范围。这里按 Blender 的实际所有权缩小为直接物体变换和已有公开标量自定义属性的 SCRIPTED 驱动。正文读取所选，选项可进一步只取活动物体，全部入口枚举当前场景，跨视层、不可见或不可选者只列为跳过。没有隐式遍历子级、材质、数据块、骨骼、粒子、修改器或节点路径。非 SCRIPTED 驱动不动。

复用 layer_cleanup 的物体模式、撤销、共享实例与来源保护。菜单阶段不读全场景。弹窗逐项展示所属物体、输出路径、表达式及跳过原因。锁定、静音、重复通道、动画叠加与共享、链接覆盖等拒绝。确认时比较来源、选区、当前帧、路径、表达式、变量引用与曲线设置，要求额外勾选。仅显示脚本文本，不调 eval、驱动求值、时间切换或更新依赖图。改变驱动会让 Blender 正常重新计算相关依赖，外观可能变化，不承诺保持姿态。

rna_animation.cc 的 rna_Driver_from_existing 用 BKE_fcurve_copy，rna_Driver_remove 只解链指定曲线并标记依赖关系。确认后以未链接场景的临时空物体备份这批原生曲线，全部备份成功才删。异常优先用 from_existing 恢复已删项（追加顺序可能改变），清理自己的临时容器，必要时保留原生单次撤销。禁止删除原物体、属性、动作或动画数据块。

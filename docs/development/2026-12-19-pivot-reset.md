# W / E / R 恢复场景方向

## 范围

本机 Maya 2026 的 defaultRunTimeCommands.mel 将 ZeroPivot 映射为 xform -ztp。translateMarkingMenuImpl.mel 的西北项则调用 manipMoveOrient 0，对应 manipMoveOrient.mel 的工具轴清零。两者分开处理。

沿用 2026-12-19-pivot-gesture.md、match-pivots、bake-pivot 和 axis-modes 的边界。D 拖动直接修改 Blender 原点和局部网格，原件没有 Maya 的独立旋转及缩放枢轴偏移。也无法仅由当前物体还原操作前的原点。[Align Origin](https://github.com/vanaf1979/Align-Origin) 只提供相对几何范围调整原点的功能，不能恢复旧偏移。ZeroPivot 保灰，不引入外部代码，不把原点移到世界零点。如需撤回刚完成的原点操作，使用已有撤销。

## 工具方向恢复

adapter.py 选择 World、Object、Component 及其他内置方向后设置对应 slot.use。原 custom_axis 的 reset 要求指定自定义方向，导致内置覆盖无法从同一入口解除。即使两个方向暂时相同，场景默认方向变更后，显式覆盖仍不会跟随。

保留 tools.move.axis.custom.reset、tools.rotate.axis.reset、tools.scale.axis.custom.reset 的西北位置及原有命令。仅在可编辑本地场景的物体或编辑网格模式、3D 视区窗口中且该工具覆盖开启时允许。沿用原生 TransformOrientationSlot.use 和通知，只关闭对应槽的覆盖，让工具跟随场景方向。场景共享此工具设置，保留命名方向、槽内原值、其他工具、默认方向、游标、物体原点和所有变换。已在继承时禁用。菜单提示明确覆盖共享范围。

待集中验收内置轴与命名轴两种覆盖、同值覆盖后切换默认方向、三个工具相互独立和已恢复时重复触发。此阶段不运行。

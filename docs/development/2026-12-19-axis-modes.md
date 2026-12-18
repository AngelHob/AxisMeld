# W / R 的轴向子菜单

Maya 2026 的 translateMarkingMenuImpl.mel、scaleMarkingMenuImpl.mel 和 manipMoveProperties、manipScaleProperties 中，模式 0 是 Object，1 是 Parent，2 是 World，3 是 Normal，4 是 Along Rotation Axis，5 是 Live Object Axis，10 是 Component。MayaStrings 把脚本中的 Local 显示为 Parent，NormalAverage 显示为 Component。

沿用 ORIENTATIONS、commands.py 自动注册、adapter.available/run 和热盒有效槽勾选。原位启用 tools.{move,scale}.axis.parent 与 .rotation，两者分别派发 orientation.{move,scale}.parent 与 .gimbal。只写本地可编辑场景的移动槽 1 或缩放槽 3。共享同一场景的窗格会一同显示，保留默认槽 0、旋转槽 2、其他工具、已命名方向和物体数据。用户已有自定义方向可重新选用，菜单勾选排除同名自定义项。

- Parent 采用原生 PARENT，跟随父物体世界方向，无父级使用世界方向。限定普通物体或编辑网格，排除骨骼/顶点等特殊父级。
- Along Rotation Axis (Gimbal) 明示采用 Blender 的欧拉旋转输入轴，非正交及万向节锁行为遵循原生，不模拟 Maya 额外的旋转偏置。需要可见的已选活动欧拉物体。transform_orientations.cc 的 gimbal_axis_object 对四元数返回 false，随后会落入父级方向。禁用不明确的模式以免误导。
- Object 仍为 LOCAL，Component 仍为 NORMAL（编辑选择的平均方向，物体模式退到本地）。不把独立 Normal 重复接到平均方向。Live 没有跟随吸附对象的内置动态方向槽，不创建临时轴。E 原有 Gimbal 保持原行为。

待统一验证父级旋转、无父级、不同欧拉顺序、非欧拉选择、命名为 PARENT 的自定义轴、方向继承与槽间隔离以及热盒实际派发。原生白名单与翻译由集成方维护。

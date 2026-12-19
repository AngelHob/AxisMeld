# Display 里的骨架物体类型过滤

Maya 2026 startup/buildDisplayMenu.mel 1196、1390 的 Hide/Show Kinematics 均分 All、Joints、IK Handles。startup/defaultRunTimeCommands.mel 4605、4892 分别调用 hideShow 的 kinematics、joints、ikHandles 标志。Blender 没有同一视区只过滤任意 IK 目标的类型位。保留 All 参考行和已接的 IK 物体路径，不以隐藏所有空物体替代。

只接 HideJoints、ShowJoints 两行，标题明确为“骨架物体（当前视图）”。在物体模式下将来源 SpaceView3D.show_object_viewport_armature 分别设为关、开，和已有多边形物体的显隐一样复用 M3 类型设置。过滤整个骨架物体，包括其骨骼控制形状，独立存在的控制物体照常遵循各自类型。显示只撤掉当前视图的类型过滤，不会强开叠加层、取消手动隐藏、加入局部视图或改动选择。

这与面板 Show > Joints 的 overlay.show_bones 及姿态 Alt+A 的透显三态独立。只改当前视区原生显示位，无场景撤销步，不设快捷键，不改渲染、其它视区、选择过滤或任何骨骼数据。沿用原生工作区视区状态保存规则。选择切换模式后按原生语义工作，不暗改用户设置。

集成时更新公共命令许可与译文。R3 实窗候选用独立副窗、一个可见和一个手动隐藏的骨架及普通物体，按状态确认隐藏及恢复范围。

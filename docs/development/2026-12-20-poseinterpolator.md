# R720 · 从单骨旋转创建形态键驱动

Maya 2026 的 defaultRunTimeCommands.mel:14971–14984 对应 performInterpolatorAdd 0/1。此处明确命名“创建骨骼旋转形态键驱动…”。仅由一根骨骼的一个旋转分量控制一个已有相对形态键，不创建多姿态插值器、姿态库或新形态键。现有“骨架与形态键权重”面板能直接识别 TRANSFORMS 变量，并将受驱动权重标为只读。

[Shapekey Driver Creator](https://github.com/revolt-randy/Shapekey_Driver_Creator/blob/master/shapekey_driver_creator.py) 已有选择骨骼和形态键的同类单对映射。本仓 rna_animation.cc 的 AnimData.drivers.new 对重复路径报错，editors/animation/drivers.cc 的 alloc_driver_fcurve 创建两个控制点。直接使用现有 RNA，无需安装、复制或执行第三方代码。

- 普通入口以 0° 到 90° 映射 0 到 1。参数格允许调整两端的角度和权重，支持角度反向。按横坐标排序后写两点，区间内线性，外侧常量。权重限 0 到 1 与目标滑块范围的交集。拒绝极近角度和常量输出。角度在内部使用弧度。
- fcurve_driver.cc 的 TRANSFORM_SPACE 使用姿态通道自身变换，排除父级、静置姿态及约束。指定 XYZ 欧拉分解，不改原骨骼的旋转模式。用 matrix_basis 的 XYZ 欧拉角估算当前映射值。确认前告知可能立即变形、复合旋转和欧拉跳变风险。驱动曲线随后由原生驱动器编辑器管理。
- 仅单选本地独享网格、一个有效骨架绑定、普通姿态骨架。拒绝混合场景、共享数据、骨架父级/约束/驱动和其它明显反向依赖、形态键动作/NLA、同一目标既有驱动、锁定或静音目标。仅接受其它可按标准路径明确归属别的形态键值的已有驱动。允许骨骼自身有普通姿态动画。菜单轮询只做必要条件，打开与确认复核来源、骨骼、目标、姿态及设置，搜索项不切换活动项。
- 操作器 INTERNAL + UNDO，仅有确认来源才可执行。通过原生 AVERAGE 单变量驱动，绝不执行 Python 表达式。失败只移除本次新增 FCurve，原无动画容器且确为空时一并还原。回退不完整时保留撤销。保持网格点、骨架和物体选择。

# R270 Shift+J 与相对步进

## 本机命令

Maya 2026 scripts/startup/hotkeySetup.mel 328–329 将大写 J 和小写 j 的按下、释放分别绑定到各自同一命令。namedCommandSetup.mel 593–594 将前者转给 MoveRotateScaleToolToggleSnapRelativeMode。defaultRunTimeCommands.mel 2465–2474 对 Move、Rotate、Scale 各自同时反转 snap 与 snapRelative。others/manipMoveProperties.mel 54–55、manipRotateProperties.mel 40–41、manipScaleProperties.mel 43–44 均以 snapRelative=1 表示相对，0 表示绝对。

|原吸附|原参考|按住 Shift+J|释放|
|---|---|---|---|
|关|绝对|开，相对|关，绝对|
|关|相对|开，绝对|关，相对|
|开|任一|关，参考反转|恢复原值|

## 已有实现与决定

transform_axismeld_snap.hh 的 effective 对 J 使用有效吸附状态的反值，临时目标固定为 SCE_SNAP_TO_INCREMENT。transform_axismeld_snap.cc 在有临时键时跳过工具专属绝对量化。transform_snap.cc 的 snap_increment_apply 对输入增量量化，MOD_PRECISION 仅缩小步距。平移使用增量，旋转使用角增量，缩放使用倍率。直接放开 Shift+J 会使 J 与 Shift+J 共用同一参考，只多出原有 Shift 精调效果。

W 的绝对网格是独立目标，曲面、顶点或其他混合吸附状态没有可反转的唯一参考。现有 E/R 绝对计算限单个静态物体、局部单轴等条件，不能覆盖普通自由旋转、多选和网格编辑。R 的相对倍率也不能保证等同于缩放通道值的相对变化。只接“关且绝对”一支与 J 重复，强制吸附则与原先开启时的 Maya 语义冲突。

保留现行两个 Shift+J 排除分支，维持 Shift 精调、普通 J、X/C/V、个人键图和原生预设，不提供重复别名或不完整切换。本次仅为语义研究，未改代码。

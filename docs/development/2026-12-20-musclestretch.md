# R779 双端拉伸与原生参数

本机 Maya 2026 scripts/muscle/cMuscle.mel:138–158、2203–2265 的设置页进入 Muscle Builder，拉伸工具从所选几何取得起止点。AEcMuscleStretchTemplate.mel:12–34 有截面缩放、分段权重和抖动等控制。本次只实现整体轴向伸缩和横截面补偿。Custom Muscle Shapes 使用 cMuscleSplineDeformerShapeUI，与普通形态键的求值和所有权不同，保留灰项。

- 一个静态本地网格，复用 R776 复制前的来源保护。默认沿世界包围盒最长轴，也可指定 X/Y/Z。起止面中心生成两个可移动空物体，第三个空物体先复制起点位置，再用原生 Stretch To 指向终点。原生静止长度上限为 1000。端点不可重合。
- R769 的 Hook 将驱动矩阵用于线性晶格的八个点，副本的 Lattice 修改器据此改变局部点位。全套新建、视区使用、保持源件与选区。拉伸约束本地 Y 沿连线，XZ 截面可选体积补偿。Blender blenkernel/intern/constraint.cc:3540 以静止长与实际长之比的 bulge 次方求面积变化，两个横向轴取平方根。限制最大面积倍率 4，极端压缩时不承诺体积恒定。没有逐段肌腹、模拟和碰撞。
- 参数对话框仅写本模块生成的独立约束的 rest_length、volume 与 bulge。检查标记、约束链、静态目标、用户关系与来源，失败恢复原值。静止长改变后同一控制点位置可能改变结果。控制器可移动，绑定后保持点序不变。R776 接入可调用 is_proxy、controls 与 source_signature；读取时不改选择或建立引用。
- 依据 makesrna/intern/rna_constraint.cc:2229–2319、rna_key.cc:26 和 rna_lattice.cc:376–392，使用原生枚举 VOLUME_XZX、NO_VOLUME、SWING_Y 和 KEY_LINEAR。已有原生约束和修改器足够，不引入外部解算包。

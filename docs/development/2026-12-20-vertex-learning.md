# R792 · 从骨架动画学习顶点形变

[Autodesk 的 ML Deformer](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-CharacterAnimation/files/GUID-13051D83-FF77-4A8C-BB4B-D6CA4D9CC82C.htm)从控制数据和目标网格学习形变。AxisMeld 的“变形 > 从骨架动画拟合形态键副本”限定为单个本地骨架驱动的固定拓扑网格。只做线性顶点位移训练，无法替代复杂关节或软体的非线性求解，不读写 Maya 模型。

## 使用的实现

Blender 已有原生形态键、驱动器和 NumPy，没有找到可直接学习顶点位移的内建修改器。参考 [SakuraEntropia/mldeformer_blender_addon](https://github.com/SakuraEntropia/mldeformer_blender_addon)，只随包带 [core/linear_model.py](https://github.com/SakuraEntropia/mldeformer_blender_addon/blob/main/core/linear_model.py) 单个拟合类。上游 Git blob 7b600af08e732256084defdc0ac28c393e39629a，2026 ML Deformer Blender contributors，GPL-3.0-or-later。保留作者和许可声明，更新文件头说明来源，沿用仓库 [GPLv3](../../doc/license/GPL3-license.txt)。不引入上游面板、依赖图处理器、神经网络推理包或模型文件。

## 数据流

1. 单选静态本地网格，只有一个保持点序的骨架修改器，骨架动作含 1–16 个有效骨骼位置、欧拉角、四元数或缩放分量。只用明确的姿态骨骼 RNA 路径与数组分量。排除场景模拟、受保护数据、多动作混合和非预期帧回调。正文使用播放范围，选项格可指定范围、采样帧数与正则强度。
2. 读取 3–64 个递增整数帧。每帧从同一依赖图取姿态通道值、局部顶点坐标和拓扑。保留当前帧及子帧，中断或失败也要复帧。训练的坐标表限制 64 MiB，其他数组按块处理。不在菜单绘制时采样。
3. 每个变化通道按最小、最大值归一化，去均值后用上游线性顶点位移模型求解；静止通道舍弃。按块训练以控制临时数组。折回均值形成 Basis，每个保留通道对应一个由 -1 到 1 的相对形态键。误差仅说明训练样本上的平均平方根残差与最大点偏移。大幅旋转及样本范围外不保证贴合。
4. 在新的独立网格上建立形态键与 Blender 原生单属性驱动。用两个线性点将通道限制在样本范围内，不使用脚本表达式。保留原物体、网格、骨架与动作。新副本默认不渲染，模式、选择和时间保持不变。无常驻处理器或额外二进制包。

实现分为输入采样、拟合、输出和操作器四部分。采样期间临时持有内存，不接受外部反序列化模型或任意数据路径。待功能阶段结束后覆盖稳定点序、退化通道、取消复帧、材质和 UV 保留、撤销、保存重开和误差。

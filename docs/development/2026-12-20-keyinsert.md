# 通道盒关键帧连接插入

Maya 2026 scripts/startup/channelBoxCommand.mel 第 265 行指定 pasteKey -connect true -time 当前时间。[Autodesk pasteKey](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/pasteKey.html) 默认 insert，仅将粘贴时间之后的原键右移剪贴片段时长，connect 将片段平移到目标值。保留原键，不使用合并或替换语义。

channel_key_insert 只读 keyframe_records.COORDS 的六个 float32 坐标及样式元组，不访问宿主。bounds 要求非空、键心时间在 ±1048574 内、坐标均有限，按原序拒绝重叠或近邻。参照 BKE_fcurve.hh 的 BEZT_BINARYSEARCH_THRESH 与 scale_keys.py，间距须大于 0.01。手柄可伸出时间边界，仍必须有限。

insert 每次处理一条目标行。各行共用所有源键的最早和最晚时间，首键较晚的行仍保留原延迟。值偏移以本行第一键为基准，对齐粘贴帧上目标值。源键及手柄一起平移，目标后续键和手柄只平移时间，跨度为零则不移动旧键。样式、插值、选择保持随键传递。无目标键时可直接插入。已有目标在粘贴帧或近邻时拒绝；严格在后方的键先让位，即使原来位于拟插入区间也不删除。按写入精度重新读取结果，拒绝越界、非有限、舍入碰撞或乱序，不排序补救。所有行须由上层先完整计算，再统一写入；异常 ValueError，不触碰原始数据。

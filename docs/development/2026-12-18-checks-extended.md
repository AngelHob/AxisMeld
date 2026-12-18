# 合并历史与活动属性串行验收

保留原 isolation 41 项、join 五项和默认快速组。join 追加 join-chain，独立 active 组包含 copy-active、separate-active-plain、separate-active-tagged、separate-active-selected。--all 共 51 项，--only 可跨组按先后去重。沿用私有桌面、独立新目录、失败即停及程序与脚本散列校验。

1. join-chain 两个进程都应采样到前台状态、零抢占、正常退出。核验真实日志、两次原件和存档 SHA-256、原始 reference 与 15 条记录。逐步比对 AB → A → AD → A 和历史回放的成员身份、来源和目录。重开后使用新的本地 ID，仍需同一持久状态。
2. copy-active 仅接受候选模式，逐条核对三种源活动状态与六条目标路径、属性值和名字对应的实际索引。separate-active 以 ArtistFace 做无标记 LOOSE、有标记 LOOSE 与有标记 SELECTED 三个独立分离，核对主件和新件在编辑及物体模式中的活动层。只观察或基线不能计入。
3. join-scale 仍为 64 件单列。交接时 old、unexpected、layers、payload_bytes 须为整数零，合并及重开层数都为整数六。其他规模的旧结果不能替代该步骤。

离线运行 python -I -B -X utf8 tests/python/axismeld_check_isolation_test.py --fixtures <主仓测试目录>。实机增量可用 python -I -B -X utf8 tools/axismeld/check_isolation.py --only join-chain copy-active separate-active-plain separate-active-tagged separate-active-selected join-scale --blender <程序> --output <新目录> --fixtures <主仓测试目录>。离线只校验调度和记录，不能代替分发包实测。

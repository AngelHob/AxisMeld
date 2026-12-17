# M64 · 在原生场景交换结果中区分面书签

依据 M50 的 native_scene.load/save、set_bindings._warnings 和 maya_quick_sets._read_role。导入与原生新建、更新副本会分别返回 quick_sets、isolate_sets 和可选的正整数 face_bookmarks。前两项不含面书签。Maya 原生跳过的混合集尚未区分角色，仍采用 [isolateSets:原因]，不能按名称猜成面书签。绑定阶段区分“跳过面书签”和“跳过某个物体上的面书签”。Max 可能报告后者，不支持传输面书签。

1. 仅修改 space_axismeld_exchange.py 的现有信息格式化。Maya 新增非零面书签计数。与物体书签同时出现时明确标注“物体”和“面”。缺少新计数或为零时旧提示不变。只更新面书签时走已有的“已更新副本”，原样复制时忽略计数，避免误报写入。
2. 仅解析已知前缀与最后一段原因，保留括号、中文、方括号和名称中的分隔符。补充混合成员、面域限制、成员不全、来源与原书签保留等提示，不能将物体名称误报成书签名称。未知原因保留原码，未识别诊断包括原生重开失败整条保留。仍按原顺序去重，最多三条和额外警告数。
3. 沿用 operator.report，后台不读窗口和区域。导入保留 UNDO 标记，成功或失败仍由原操作返回，不调用撤销、不加弹窗、不改 FBX 路由、信任或覆盖校验。无数据层改动。
4. 在原纯测试夹具中模拟两种语言、无窗口、Maya 新建与两种更新、原样复制、警告和失败、Max 排除。仅验证操作返回及报告、UNDO 声明与无额外调用。实际撤销栈和后台界面显示需宿主另行验证。

## 本轮结果

在本候选目录执行 `python -B -I -X utf8 tests/python/axismeld_exchange_ui_test.py -v`，14 项纯测通过。其中新增 test_maya_face_reports 与 test_face_bookmark_skips_and_rejected_copy，其余 12 项沿用原断言。模拟后台无窗口配置和真实操作类，不启动宿主、不实际操作撤销栈。仅在带面计数的汇总中使用 Object bookmarks 和 Face bookmarks 区分两种书签。

# M4 · 从相邻按钮移除分隔线后的恢复

依据 [每页恢复](2026-12-16-shelf-retention.md) 与 [直接右键移除分隔线](2026-12-17-shelf-separator.md)。基线 392a372。保留第 1 版 shelves.json、默认工具、拖放、图标、中文文案、菜单结构和场景撤销行为。

## 问题

在内置页或个人页放置「移动、分隔线、分隔线、移动」。右键第一个移动按钮选择「移除后方分隔线」。同一条线若直接右键移除，会在本页获得「恢复刚移除的分隔线」。从相邻按钮删除时没有恢复记录。重复执行同一旧操作还会删除顶替的第二条线。

space_axismeld_shelf.py 中 AXISMELD_MT_shelf_button 仅给 remove 传 revision，AXISMELD_OT_shelf_edit 中 remove_before 和 remove_after 分支只 pop 相邻项，跳过直接移除时的版本检查和保存成功后记录。原有测试只核验按钮菜单中这两个操作的名称，未覆盖它们的执行。原有拖动通过 shelf_drop 和 shelf_config.insert 处理，重复键使用原槽位；图标按钮由 _button 设置帮助文本，菜单命令按钮用翻译后的标签。此次不动这些路径。

## 修正

保留既有菜单和命令 ID。右键相邻移除与直接移除都传同一个配置版本。先验证活动页、原按钮槽位、预期键和确有相邻分隔线，再把实际删除槽位交给直接移除的既有保存流程。仅成功保存后记下真实槽位、分隔线键和当前完整顺序。其余页的恢复不变。保留手工调用未传版本时的既有兼容语义，过期的菜单操作拒绝执行。插入和左右移动规则不变。

## 验收

扩充 tests/python/axismeld_shelf_separator_test.py，使用原有临时目录和菜单夹具。覆盖内置、中文个人页、首尾分隔线、连续分隔线和重复按钮、旧操作重放、跨页独立恢复及磁盘冲突不改恢复记录。先在旧实现运行新反例，再核对新实现和配置回归。仅离线 Python，实体鼠标及窗口命中留待另测。

2026-12-18 离线结果。旧实现 5 项通过、3 项新增反例失败。相邻移除后两页均无恢复记录，重复执行旧命令返回 FINISHED。候选分隔线 8 项和配置 15 项均通过。集成后在仓库根目录执行

~~~powershell
python -I -B -X utf8 tests/python/axismeld_shelf_separator_test.py
python -I -B -X utf8 tests/python/axismeld_shelf_config_test.py
~~~

## 私有窗口补测

复用 axismeld_shelf_events.py 已验证的工具架第一按钮逻辑坐标与 axismeld_bar_controls_events.py 的窗口、菜单来源观察和截图读取。在后者新增独立 --adjacent-only，不影响旧调用。指定 --fixtures 时从该目录读取监测与隔离环境。中文个人页依次放置移动、两根分隔线、移动。每次右键后须确认菜单来源为预期页、首个移动按钮和槽位 0。用菜单导航依次点亮两条参考行和目标行，按三幅图的差异定位目标高亮条，再用鼠标左键点击，不按回车执行。定位不明确直接保留截图并失败。

点击「移除后方分隔线」后必须只删槽位 1，确认内存、文件和备份以及页内恢复记录。再次右键同一按钮，点击「恢复刚移除的分隔线」，确认原顺序、备份、恢复记录消耗和场景状态。保留目标坐标和截图。产品候选已安装到测试版后，使用新目录执行

~~~powershell
python -I -B -X utf8 tests/python/axismeld_bar_controls_events.py --adjacent-only --fixtures tests/python --blender $exe --output $out
~~~

## 宿主结果

在隔离配置的中文个人页执行了两次真实右键菜单。鼠标点击后方移除和恢复后，文件与内存中的分隔线数量为 2 → 1 → 2。原按钮和第二根线不受影响。进程正常退出，监测期间未激活用户前台。

# 引用编辑器随个人工作区恢复

基线 `cf5c5f680df`。按[单实例入口](2026-12-21-single-outliner.md)，引用编辑器由大纲的库显示模式、启用类型筛选和库类型共同识别。工作区仅保存 OUTLINER，重建时会创建默认视图层大纲，导致引用入口无法定位原页。

捕获和定位共用同一个原生判断。仅对符合条件的页写入可选布尔字段 `reference_editor`，重建该页时恢复上述三个条件。保留旧布局缺省行为，无法从历史缺失字段推断原用途。普通大纲无新增字段，交换校验拒绝其他编辑器及非布尔值。不保存筛选文本、文件路径、库数据和选择，不改动 .blend 格式。

实窗用 `axismeld_editor_containers.py` 的 `AXISMELD_EDITOR_FLOAT=references`。保留初始普通大纲，将时间轴改成库筛选大纲以构造第二种角色。核对捕获前、工作区重建后的两个角色和原生定位。另跑交换校验与原有 persist。

0.1.1 旧包实窗复现，1600 × 950，界面缩放 100%。原始两页分别为 `LIBRARIES / True / LIBRARY` 和 `VIEW_LAYER / False / COLLECTION`，工作区重建后两页均为 `VIEW_LAYER / False / COLLECTION`。离线交换检查使用 `python -B tests/python/axismeld_workspace_presets_test.py`，新增校验前合法标记被拒绝，更新后 15 项均通过。

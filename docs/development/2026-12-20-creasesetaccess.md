# 折痕工具 · 快速创建与调回组件集

依据 Maya 2026 的 scripts/others/polyCreaseOptionsPopup.mel，保留 [现有折痕集](2026-12-19-crease-set.md) 的普通组件集语义。原视区通过 INVOKE_DEFAULT 调用 axismeld.crease_quick_set，原生环只传固定 action，目录和用户名称留在 Python 弹窗。操作不赋权，不申请独立热键，不另建持久目录。

- CREATE 在单个可写编辑网格、纯点或边选区内立即创建。遍历该网格普通组件集的所有目录名，含面和混合域，取从 creaseSet1 起最小未占用序号。交给已有 component_set 的 CREATE 处理最终去重和撤销。
- NAMED 在同样前提下调用 crease_set 的 CREATE 页，沿用原名称输入、选区和来源复核。外层结束后由原窗口接手，取消不建集。
- RECALL 不要求预选。通过 popup_choices 和原生搜索弹窗列出单域点集、边集，标签用域区分，标识用集合令牌。打开只读目录，选行时再次校验编辑环境、来源、所有者和原始目录。component_set 的 SELECT 负责成员证据、切域、调回可见成员和隐藏提示，缺失或完全不可用时不清选。没有符合条件的记录则提示后返回。
- 路由本身无 UNDO，写操作均交给现有带 UNDO 的操作器。没有根据名称拼接命令，也不在热盒、可重放字符串或新文件中保存成员名称。

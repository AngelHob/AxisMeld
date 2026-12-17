# M76 · Maya 2026.2 组件独显现场证据离线核对

仅读取 selection01 目录的 result.json、progress.json、events.jsonl 和可选 launcher.json。输出 JSON 至标准输出，绝不写回证据目录，不导入 Maya、Qt 或宿主测试模块。以 axismeld_maya_isolate_selection.py、axismeld_maya_isolate_panel.py 及 axismeld_maya_components_panel.py 的现有字段为依据。这是一次现场核对，不是给未来 Maya 规定异常行为。

1. 对齐两个结果文件和逐条事件，核对 20260200、主副面板身份、点击与 QAction 信号、命令路由、种子、选择掩码、主窗焦点、两物体 visibility、副窗始终未独显。检查原始选择、分类、域和范围内外成员，不能仅比较数量。
2. 用 5×3 平面与点 14、边 15、面 7 的已知闭包核对临时集合和 filteredObjectList，分别重算独显、退出后与非独显对照。SelectAll 应覆盖该域全部组件，InvertSelection 应恰好排除种子。maya.cmds.select(all=True) 单独列为对象与附带节点路径，不从它推导组件全选。关闭独显后允许 filteredObjectList 保留旧数据，判定使用面板 on 及当前选择。
3. 每次书签操作同时记录点击信号、两面板菜单回读和实际 filtered。手工面 0、A、A+B、B、手工面 0 是对照序列。计算实际在哪些步证明并集、哪些步偏离和是否连续符合。首轮 B 的空回读是待解释观察，不设为通过条件。filtered 为 null 表示没有返回过滤列表，不能据此判断像素是否全空。
4. 退出单列，区分行为记录完整、宿主发出 shutdown 请求、退出等待时出现校验弹窗、启动器回执是否存在及退出码。任何退出码都不能证明弹窗获批。缺回执时不可推论宿主仍在运行，也不可标记退出成功。返回 0 只表示证据及所列命令比对成立，不表示五步交互或退出已通过。行为记录矛盾、缺失或运行时对照不符时非零退出。

```powershell
$b = 'D:/source/AxisMeld-build'
python -I -B -X utf8 "$b/maya-isolate-evidence-20261218/stage/tests/python/axismeld_maya_isolate_evidence.py" --output "$b/maya-face-bookmark-union-20261218/selection01"
```

## selection01 离线核对结果

result 和 progress 的 SHA-256 均为 `895254987841297c0fb0433f050d1f7696991bcd7deff1e5dcc495aee6da5501`。313 条事件中的 78 个状态、18 次命令、23 对点击与信号、10 次菜单回读均能对齐。主窗 modelPanel3，副窗 modelPanel1 全程未开启独显且没有勾选书签。对内存副本分别修改路由、点击信号、菜单与选择记录，四次均被拒绝。缺启动器回执的内存对照返回 unknown_no_receipt。

|域|种子|独显面|SelectAll|InvertSelection|两命令各自范围外数量|
|---|---|---|---:|---:|---:|
|点|14|6、7、11、12|24|23|15|
|边|15|1、2、3、6、7、8|38|37|21|
|面|7|7|15|14|14|

两条运行时命令在独显、退出后和普通对照的逐项结果完全一致。select -all 的 API 路径在独显内还选到 groupId1，退出和普通对照都只剩 Control 与 Patch。框选和屏幕像素没有测试。

五次信号都为真，面 0 保持选中。主窗回读依次为手工面 0、A 的 6–7、两项均未勾选且过滤列表为空值、A 的 6–7、A+B 的 6–8。仅第 5 步证明过滤列表存在并集，第 3 至 5 步偏离连续切换计划。无法从空值判断显示画面或原因。

退出请求后 3、12、30 秒均观测到 QDialog 和 checksum 标志。launcher.json 报 GUI timed out，未证实正常退出或校验提示获批。

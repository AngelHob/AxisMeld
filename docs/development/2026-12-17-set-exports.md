# 快速选择集的 glTF 导出边界 · 2026-12-17

## 复现

隔离后台的 groups-20261217/review_ui/linked.log 记录了只导出 Cube、启用自定义属性的 GLB。节点 extras 附带对象标记，场景 extras 附带完整快速集目录，包含未选中且隐藏的 HiddenUnselected。用户已有同名字段时 glTF 给系统字段追加 .001，仍然泄露名称、成员和令牌。普通同名属性应原样保留。

## 最小改动

只改内置 glTF 导出器 blender/com/extras.py 的 System Custom Properties 分支。用户自定义属性与系统属性在 Blender 中分库存储。用户自定义字段无论名称、格式或值都不参与过滤。系统字段按所有者、键和格式区分。对象组件目录沿用 AMCS1:，对象成员标记识别令牌与槽位，场景目录识别 v1/v2 JSON 开头及首个固定长度的令牌。仅判断特征，不展开大型成员列表或依赖当前视图、插件注册顺序和选择。保留其它类型和不相关字符串，不改变已有重名后缀逻辑、导入、保存和动画指针。

## 复测

使用隔离的后台新场景。先记录纯用户字段对照。添加多个对象集、一个隐藏的未选对象、共享标记的多个组件集。分别导出当前和旧版格式，检查选中对象 GLB 的 JSON 与二进制数据、用户同名值、非同名值、隐藏对象名及令牌，对比导出前后源数据。对合法用户值故意使用和系统格式相同的文本。另核对 FBX 开启自定义属性后的标记。若需要改其他导出器，单独评估。手写损坏数据与未来未知格式不属于格式识别保证。

~~~powershell
python -B tests/python/axismeld_set_exports.py --blender $candidate --output $fresh
~~~

## 验证记录

- groups-20261217/review_ui/before 的未修复候选在 current.glb 检出隐藏对象名、两个集名与两个令牌。纯用户字段对照成功。
- review_ui/source 显式在后台进程加载修订的 extras.py，再执行同一测试。user-only、current、legacy、unresolved 四份 GLB 的 SHA-256 均为 63e7ff70291f175d420dc93e3860015755da2c16437bf729c901f8c0d65a0cc1。四份 FBX 的用户字段存在，未检出预设的系统标记。此实验只验证脚本源码，候选安装目录未改动。
- review_ui/usd.log 额外观察 USDA 的仅选中对象导出。对象用户字段存在，未检出系统目录、令牌和内部层名；该选项下没有导出场景自定义字段。没有调整 USD 或 FBX。
- 主线程同步后，review_ui/installed 从实际候选独立启动复测通过，未注入源码。extras.py 与仓库 SHA-256 一致，四个 GLB 同上述哈希，四个 FBX 字段检查通过。

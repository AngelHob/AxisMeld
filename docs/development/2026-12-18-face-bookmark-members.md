# M51 · 直传中的面书签成员

主仓基线 1ca2137a693，叠加 M46 的 AMFB1、face_bookmarks API 和原生能力标记。只调整 exchange/set_members.py 及其独立纯测。文件指纹、来源清单、宿主协议发送、原生再验证由外层负责。

## 输入与角色

1. 保留 install、validate 入口及返回值。可选 faceBookmarksVersion=1 与 faceBookmarks 必须成对出现，角色为 FACE_BOOKMARK，仅收非空纯 FACE 成员，检查索引、面环方向、真实映射及可写性。原 isolateSets 仍只收 OBJECT，quickSets 可含普通 FACE。任何无效成员使整组跳过。三类组的源 UUID 统一统计，重复全部拒绝。仅显式能力可导入面目录。
2. 两类书签共用名称空间，同批重名拒绝，导入遇到已有本地书签时只给新记录追加后缀，预占同批所有原名。物体书签的旧标签比较时去首尾空白，不回写旧字符串。普通快速集独立。按 token、原角色与来源收集，不按名字归并。
3. 捕获面书签只在 capture(..., face_bookmarks=True) 时开放。仅按整个组及全部所有者收集，扫描范围外副本与共同来源，包括其他场景。未选角色不能借令牌或来源绕过检查。实例、部分组、损坏层和不一致目录按已有组件逻辑拒绝，旧版 Max 路径不计算网格并提示 MAX_FACE_BOOKMARK_UNSUPPORTED。

## 事务

物体组与物体书签先在内存汇总目录、标签、来源和待登记缓存，不让逐组 CREATE 提前触碰 RNA。组件和面书签在同一临时 BMesh 分开借层，M46 负责纯面捕获及跨角色键冲突核验。两类组件目录既有值都禁止覆盖。对每个 Mesh 合并一次图层写入清单，仅向空闲名称添加，到新的 BMesh 回读全部成员。一次 set_management.publish 发布全部 RNA，成功后才安装物体缓存。出错仅当原字段确认无变化才回收本次新增层，恢复活动属性。新建目录不跨角色借层，不碰用户层和既有目录。字段恢复不完整时保留新层以保护已发布的引用。

## 纯测边界

使用本地记录、M46 组件算法与模拟三角网格、模拟 RNA 属性。检验三类 UUID、同名后缀、角色伪造、输入错误、完整组与来源、同一网格双目录、现存用户属性、失败回滚、未完全恢复、旧能力和 Max 不求值。无外部宿主。真实 Maya、Blender 及 .blend 重开由主线程串行验证。

## 结果

在主仓根目录以 python -B -I -X utf8 运行本阶段 tests/python/axismeld_face_bookmark_members_test.py，参数 --fixtures D:/source/AxisMeld-phase0/tests/python --core D:/source/AxisMeld-build/component-bookmark-core-20261218/stage。完整仓库合入后可省参数。首次自检发现名称预占阶段会将非 AMFB1 的外来字符串当作本系统的目录解码，已只识别标记的目录；实际写入仍拒绝覆盖任意非空字段。最初测试直接导入既有 Rebuild 类也让 unittest 自动发现该类，改成只引用夹具模块。

最终新增 9 项通过。再以相同候选覆盖导入路径，既有 axismeld_isolate_bindings_test 和 axismeld_max_quick_sets_test 共 21 项通过。测试覆盖单次 publish、用户层保留、失败完全与不完全恢复、三类组 ID、过滤后角色冲突、共享实例、外部来源、非法索引和旧宿主拒绝。模拟不构成 Maya 侧 UUID、原生文件和真实 .blend 重开验收。

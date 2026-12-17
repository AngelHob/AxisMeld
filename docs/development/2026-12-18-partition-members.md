# 物体模式多件分离后的整物体成员（M103）

本项只覆盖没有 AMCS1、AMFB1 的分离路径。原生分离要把同一原件对应的三个新件全交给 _memberships，并逐件解除原件回执。若按原件去重，只会剩下一对。

## 场景与预期

1. 在独立后台工厂场景内替换一次 direct.read，输入自制 .ma 文件头及两节点传输数据。使用 direct.validate、native_scene.load 生成实际绑定、回执、摘要和清单。没有解析 Maya 文件，也不向外写回。原件 a 是清单锚点，四个断开四边面用整型 PartId 区分。参照物 b 保持单面。
2. 三个导入快速集 Assembly、CarrierOnly、GuideOnly 起始为 [a,b]、[a]、[b]。另建本地 Reverse 为 [b,a]。物体模式仅选 a 一次 LOOSE 分离。令 x,y,z 为按原岛顺序生成的三个新件，前三个涉及 a 的组在原有槽后分别追加 x,y,z。检查每一槽标签、整组解析、回选对象及活动对象。两个原名交给无系统标签的新物体使用，并让新件有机会占用 Reverse 的旧名称，旧标签不应解析到冒名者。
3. 同名物体书签 Assembly 只含 a，分离后为 a,x,y,z。Reference 只含 b。原计数仍为下界。核对标签和原生传输层全量收集结果，限制到原始 a,b 时所有缺件组均整组报 PARTIAL，不影响完整组。后台不触碰视窗状态。
4. 原件和参照物原始回执逐字节不变，清单仍只在锚点。新件无来源和清单。检查所有同名用户字段、无组件目录、无追踪层。保存并禁脚本重开，重复核对，比较序列化状态与文件散列。

## 验收

运行 python -B -I -X utf8 axismeld_partition_members.py --blender <程序> --fixtures <仓库/tests/python> --output <新目录>。仅使用独立后台。检查 states.jsonl、events.log、result.json 与 members.blend。失败停在首个不满足的断言并留下该阶段的原始标签。未覆盖窗口操作、组件分离和外部宿主。

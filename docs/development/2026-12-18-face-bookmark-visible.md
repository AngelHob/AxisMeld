# M59 · 保存当前视窗独立显示的面

M46 的组件写入事务和 M54 的双向书签查重保留不变。当前选中面可能与独显面无关，切换点边模式后甚至没有选中面。仅在调用者显式提供当前掩码时，取代读取选择的步骤。不得借助临时选择、显隐或模式切换取样。

## 数据契约

- face_bookmarks.edit(context, action, *, token='', name='', visible_faces=None) 保留原默认。仅面书签 CREATE、UPDATE 可提供非空 tuple[int,...]。原快速集不增加公开入口，普通 ADD、REMOVE 等不消费掩码。
- 调用端必须从同一视窗、同一编辑对象的有效独显会话即时取原始 BMesh 面序号，负责拒绝过期掩码、错视窗和已改变的拓扑。裸序号无法证明这些信息。数据层检查唯一编辑对象、活动与编辑对象一致、原始 Object 和 Mesh、单用户可写编辑网格。拒绝共享网格、多个编辑对象、求值副本与链接或覆盖数据。
- 不读当前选择和选择模式。空元组报 COMPONENT_EMPTY，非元组、非精确整数、负数、越界、重复报 DATA，任何隐藏面报 UNAVAILABLE。只读 BMesh 面查找表，按序号升序提交，不做部分过滤。CREATE 即使 total_face_sel 为零也检查该物体所在的全部场景与两种书签。UPDATE 沿用原组名、来源与参与者保护。
- 只替换 _edit 的输入来源，继续用 _commit 对照拓扑、验证旧目录、发布或回滚，返回新令牌。无新格式、新持久字段或临时全局状态。

## 验收

纯 Python 在 M46/M54 叠加环境检查路由、非法掩码、身份、零选择跨场景重名与旧接口。独立后台夹具在新实例使用原生 BMesh 核对点边面模式、选择历史、活动面、隐藏与未选中面、写入失败回滚、存盘重开。此阶段仅静态检查后台夹具，不验证视窗掩码来源或绘制。

在 stage 运行以下命令。第一条已通过 5 项纯测，第二条待集成 M46、M54、M59 和原生能力的隔离运行时。后台脚本语法检查通过。

~~~powershell
python -B -I -X utf8 tests/python/axismeld_face_bookmark_visible_test.py --repo D:/source/AxisMeld-phase0 --names D:/source/AxisMeld-build/bookmark-names-20261218/stage
python -B -I -X utf8 tests/python/axismeld_face_bookmark_visible.py --fixtures D:/source/AxisMeld-phase0/tests/python --blender $exe --output $newDir
~~~

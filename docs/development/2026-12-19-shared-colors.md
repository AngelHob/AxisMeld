# 从当前颜色属性选择共享网格实例

Maya 2026 scripts/others/polyColorSelectSharedInstances.mel:19–34 要求单选。普通颜色集由所有实例共享；逐实例集另按 shareInstances 的实际成员选取。polyColorShareInstances.mel:21–32 则改变现有实例所属的颜色集组。

仅映射 SelectSharedColorInstances。color.select_shared_instances 在物体模式检查一个可编辑活动网格、有效非内部活动颜色属性和当前视窗可选的另一同数据物体。复用 object_select.cc:468、643、700 的 object.select_linked(OBDATA, extend=True)，按真实 Mesh 身份扩选，保留活动项、范围外选择和原生撤销。只表示原始 Mesh 的 POINT 或 CORNER 颜色属性共享，不承诺材质、求值后显示相同。不动选择链接数据旧命令；该命令没有活动颜色前提，默认先取消选择。

- ShareColorInstances 不接。链接整个 Mesh 会同时替换几何、其他属性和组，复制颜色也不能保留共享关系。
- SelectVertexFaceMask 和 ConvertSelectionToVertexFaces 不接。defaultRunTimeCommands.mel:20336 和 PolySelectConvert.mel:164 将选择域切为 pvf。rna_scene.cc:2186 仅有点、边、面，bmesh_marking.cc:123–133 同样没有独立面角选区。相邻面共点的两个角应能单独选择，选择顶点、转换颜色存储域或拆点都会改语义。
- 查阅 [HUE](https://github.com/Fardreamer-Labs/HUE)（GPL-3.0），其绘色操作利用现有选择域与颜色域，不能提供逐实例共享关系或独立面角选区。不引入依赖。

待统一验收普通与关联副本混排，同名不同 Mesh 排除，隐藏或不可选、没有活动颜色、单用户、已有多选，撤销后保留活动对象和所有 Mesh 身份。

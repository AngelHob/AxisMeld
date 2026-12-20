# R832 布料副本的碰撞名单与自碰撞排除组

本机 Maya 2026 scripts/muscle/cMuscle.mel 中的 cMuscleSmartCollide.mel 把多个输入接入一个随时间变化的变形器。cMuscleSelfCollisionUI.mel 用命名 A/B 点集记录自碰撞分组。现有 muscle_keepout 是跟随控制，muscle_collision 是接近修正。这里使用原生 Cloth 的两个真实子集，明确为单向碰撞与单个排除组，不模拟多物体互推、肌肉解算或 A/B 组互碰。

- deform.muscle_multi 以活动无修改器静态网格为布料来源，既有 Collision 网格须另外选择 2–32 个。清单逐项勾选至少两个，单独创建不挂场景树的物理集合，保持原场景及原集合成员不变。MOD_cloth.cc 用 IDWALK_CB_NOP 持有集合指针，因此新集合保留假用户，后续手动删除副本时集合仍可复用。collection.cc 的 BKE_collection_or_layer_objects 在指定集合时直接使用其对象，collision.cc 按指定集合取得碰撞体。只给副本开物体碰撞，关闭自碰撞。
- deform.muscle_self_group 选择一个静态网格，复用网格已有 1–32 个顶点组。按 cloth.cc 和 collision.cc 的原生规则统计三个顶点权重都大于零的三角形数。只允许选一个有实际排除且未全排除的组。副本开自碰撞、关闭物体碰撞。无隐藏几何，整面界限按 Blender 三角化，不按原多边形数。

均使用当前场景起始帧、唯一单用户本地可见可选对象，保护正在计算、共享及缓存场景。菜单只取输入资格，确认时对比视图、选择、几何、目标及分组签名。仅新建副本和其原生布料修改器，原位置线框，不渲染，默认受重力和场景力场影响。不附加碰撞修改器，不改变已有权重、时间或选择，不启动播放或烘焙。新内存缓存在用户后续播放中计算。失败按本次新 ID 清理，外层一次撤销。

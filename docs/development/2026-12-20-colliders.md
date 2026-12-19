# 按类型选择、隐藏与显示碰撞网格

Maya 2026 的 defaultRunTimeCommands.mel 第 1912、4720、5006 行使用 SelectAllNRigids、HideNRigids、ShowNRigids。选择作用于 nRigid 的变换，后两项切换其可见性。makeCollideNCloth.mel 将 nRigid 加入被动系统。这里在同一菜单位置标为“碰撞网格”，对应 Blender 物体自身布料、软体等物理系统使用的 Collision 角色，不声称实现 Nucleus。

MOD_collision.cc 的 deform_verts 在缺少 pd 或未启用 deflect 时直接退出。rna_object_force.cc 的 CollisionSettings.use 对应 deflect，关闭后可留下修改器。三入口统一使用 selection_by_type_ui._matches，要求 MESH、存在视口启用的 COLLISION 修改器且 Object.collision.use 为真。读取原物体设置即可，不依赖碰撞缓存或求值图，也不测试当前是否发生碰撞。刚体、布料、力场或流体效果器身份本身都不足以命中；同时具备独立 Collision 角色的物体按该角色算一次。

追加枚举，保留旧值顺序。选择走 select_by_type 当前可选集合，未命中不清选。隐藏与显示走 visibility_family 的当前视层路径，不碰对象全局可见性、集合、渲染与物理设置。隐藏只作用于当前可见项。显示含用户手动隐藏的可恢复项，须展示完整名单并确认，来源或名单变化时取消。不放开后台直接显示、隔离、库与只读对象写入。沿用原撤销保护。仅绑定以上三条 RTC，不接删除、求值或拍屏控制。

后续关注单独刚体、仅流体效果器、关闭碰撞但保留修改器、关闭视口修改器、双重角色、手动隐藏与确认期间改组。

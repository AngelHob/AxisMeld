# 当前集合资产的公开物体与挂点

[Maya 资产节点公开](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-EB86A4B0-DFAC-4B14-AB52-7355F09500B0) 和本机 doPublishRootTransform.mel、containerAutopublishRoot.mel 区分选择变换、父挂点、子挂点，同一节点可承担多个角色。此处为 Blender 本地集合资产登记真实成员引用，不改变父子层级、物体资产标志、选择和网格。定位与挂接由读取端另行执行。

asset_members._stamp 复核当前视区 axismeld_current_asset()，只允许本地可写资产。公开仅接受物体模式下唯一选中的活动成员，允许嵌套集合中的真实成员，不展开实例。公开节点可命名，挂点和选择变换正文采用按角色区分的名称，选项可自定。用 set_management 的 UUID 和名称规则，公开名在资产内唯一，同一物体同一角色禁止重复，选择变换只能有一个，先取消才能替换。取消按角色选一条，用令牌核对，不自动解除其它角色。确认前完整复核视图、选区、资产、成员、公开记录与引用用户数。

集合的 _axismeld_asset_nodes_v1 组含格式标识和 UUID 子组，各存公开名称、角色以及原生 IDP_ID 物体指针。idprop_py_api.cc 的 idp_from_PyMapping 先构造独立组，再由 IDP_ReplaceInGroup_ex 替换。ID 用户计数由 Blender 维护，不手动增减。每条公开引用占一个物体用户。取消只释放对应引用，若会失去最后一个真实用户则须先把物体重新链接到集合。损坏或同名外部字段拒绝改写，确认后仅一次整组写入，失败按原记录回退，保留撤销。重命名保留关联，离开集合或删除物体只将引用视为过期，允许显式取消，绝不按名字重新绑定。

records(collection) 给出 Record(token, name, role, obj, valid) 的元组，包含过期项。resolve(collection, token, role=None) 只返回当前有效物体。signature(collection) 给操作弹窗提供纯值签名。读者不能跨事件保留 RNA，损坏记录抛 ValueError(中文, English)。

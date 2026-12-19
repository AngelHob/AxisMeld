# 视区的当前集合资产

参考 Maya setCurrentContainer。显式指定集合资产后，仅为本视区的选择、成员编辑提供默认集合，不会自动加入新物体、重设场景活动集合或修改成员。不改资产、工程属性、用户设置或物体资产行。HUD_CURRENT_ASSET 开启并存在当前集合资产时，额外显示 Current Collection Asset。

- Maya 3D 视区按 ViewCache 和场景隔离，四视共用。只认可当前 Main 的本地、非覆盖、已标为资产的普通集合，允许没有挂进场景的集合资产。场景切换、缓存销毁、撤销或身份失效清空。明确传 None 也可清除。禁止以同名集合替补。
- 持久身份仅使用 session_uid，不保存 Collection 指针。RNA 取实际 ID 时使用 BKE_libblock_find_session_uid 限 ID_GR 查找。普通重绘读取缓存名称，名称不参与身份判断。重命名、资产、集合和窗口等相关通知只令名称失效，下一次需要时重新解析一次。
- 只挂在其他场景的集合不能设为当前目标。菜单只需判断有无时调用 axismeld_has_current_asset()，使用 HUD 同一缓存。列出菜单时一次调用 axismeld_current_asset() 后比较行，执行前重新读取实际目标。axismeld_set_current_asset(collection) 拒绝无效目标时不替换已有值。
- 待验独立集合、同名重建、去资产标记、不同视区、切场景、原物体资产与集合资产并列显示。

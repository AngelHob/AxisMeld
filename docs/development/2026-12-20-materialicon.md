# R667 右键材质行的原名和图标

仅处理 context.component_menu.assign_existing_material.m<uid> 和 context.component_menu.assign_favorite_material.m<uid> 两组动态叶行，要求同组实际 command 和正十进制会话 UID。父目录、固定管理项、旧 data 入口与其它同命令入口维持原处理。权限由已有菜单解析与执行层负责。

hotbox_display_label 在进入翻译之前返回材质原名，测宽和实际绘制使用同一名称。图标在原有语义图标槽显式指定 ICON_MATERIAL，勾选、快捷键、参数格、命中矩形和位置全部沿用原逻辑。即使词元回退也能猜中材质图标，动态行不再依赖词元先后顺序。

BKE_libblock_find_session_uid 和 BKE_libblock_find_name 都遍历材质链表，Main::id_map 只用于读库。绘制不扫描文件或缓存 ID，不发起预览渲染，不创建纹理。当前协议只传名称和身份，因此采用 Blender 内置材质图标。

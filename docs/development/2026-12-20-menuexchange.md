# R585 标记菜单独立交换文件

交换扩展名为 .axmmenu。文件采用 UTF-8 JSON，最多 64 KiB，外层严格为 schema_version（整数 1）和 payload。payload 只有 marking_menus、zone_buttons、center_buttons、center_rmb_popups。完整保存四页、八方向、可选短标题、页间子环、四个外区及中心三键、中心右键优先级。文件不包含可执行脚本、热键、外观或热盒可见行。

read 对所有层级拒绝重复键，复用 hotbox_profiles.validate_settings 和 marking_profile 对完整页、命令白名单、中心菜单、循环与展开预算的约束，返回四键字典及文件原始字节 SHA-256 十六进制修订号。merge 即使只导入一组也先验证整个文件，按选项深复制替换全部四页或全部分配与右键优先级；只导入分配时个人环编号指向本机原页。两组选项均关闭时拒绝。由外层确认后重新读取并比较修订号，再调用 hotbox_runtime.apply_marking。

沿用工具架本地文件限制，拒绝相对路径、上级跳转、共享路径、链接及重解析点和特殊文件。write 仅补缺少的后缀，不创建目录，不覆盖现有目标，复用 shelf_config._atomic_write 的独占发布。读写模块不操作运行时或用户偏好。

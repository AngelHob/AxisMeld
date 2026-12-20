# Space 热盒标题重复的原生通信

沿用热盒快照的同步 WM 操作器调用。只接受 common、modeling 下的单级标题及 pane.view、pane.shading、pane.lighting、pane.show。标题只表示历史范围，返回内容不直接派发，调用方按当前菜单快照复核行及命令。

axismeld_hotbox_history 首先清空 C++ 输出以及已注册的窗口管理器返回字段。传入 title、clear，以 ExecDefault 调用 AXISMELD_OT_hotbox_history。返回后重新取得当前窗口管理器，仅读取同一管理器且成功完成的查询，行与命令必须同时非空。成功、取消、空结果均清除临时字符串。清空请求无需返回字段，按操作器结果判断。查询不触发模态工具交接。

axismeld_hotbox_dispatch 末尾两个可选参数仅在标题符合范围、行非空且脚本同时声明两个字符串属性时成对传递。无参数或旧版脚本继续原路执行。原有 polygon_row、control_uid、模态工具交接与文件释放令牌各自保持独立。

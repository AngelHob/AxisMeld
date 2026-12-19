# 热盒删除当前个人布局记录

基线 c96201acedf。Maya scripts/others/workspaceHelperProcs.mel 的 deleteCurrentWorkspaceLayout 读取当前布局名、默认取消，二次确认后删除。AxisMeld 的顶栏附加菜单和工作区选择器已有按名称管理个人快照的入口。仅在热盒原行 maya.common.windows.workspaces.delete_current_workspace 接入 workspace.delete_current_workspace，显示“删除当前已保存的布局记录…”。沿用 config.remove，保留工程工作区、所有窗口、当前布局、上次布局数据和其它个人记录。不宣称支持删除 Blender 工作区或撤销配置文件操作。

* 仅在 SAVE / UPDATE 写入成功或从 profiles 中明确 OPEN / RESET 记录时，将该条记录的实际对象引用、配置目录、工作区 session UID 和窗口身份存于已有 _live。原生模板派生的个人记录可保留其 builtin 来源，依照 _checked_preset，仅凭模板标志或同名均不足以删除。未保存预设、自动恢复的 session、跨工程重绑、来源窗口变化、同名替换、未完成恢复、多个在用副本均拒绝。当前项目布局的调整不改变个人记录本身。
* 延迟至热盒松开，原窗口、屏幕、场景、工作区和配置修订须匹配，关闭后重查。独立操作器不接受目标名输入，显示精确记录名、删除范围与无法通过撤销恢复，默认取消。直接 EXEC 不可用。按钮确认再核对原记录对象、磁盘版本和写入条件，复用原 _apply DELETE、带锁 revision 复查、备份和原子替换。不向热盒快照写入记录名或路径。
* 绘制不加载个人布局文件，使用已登记的会话信息。磁盘权限、文件替换等在点击时检查，最终由 config.save 阻止并发覆盖。未明确绑定时仍可在原选择器按名称管理。用户配置保持原格式。
* 待验只允许 R3 夹具私有配置，观察热盒来源、取消、同名替换及仅清记录后会话和工作区保留。

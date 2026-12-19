# 本次会话的最近项目

Maya 2026 的 FileMenu.mel 从 RecentProjectsList 生成菜单并限制条数。Blender 5.4 以当前文件所在目录及其父目录中的项目配置确定归属。这里使用 `maya.common.file.recent_projects` 对应的原生动态菜单 `AXISMELD_MT_recent_projects`。用户进入项目内最后文件的打开界面，无独立更换项目根目录的行为。热盒仅引用菜单，不枚举项目或保存文件名。

## 来源与清理

注册类后，在 bl_operators.project.register() 之后调用模块 register()。原生项目逻辑在 load_pre 和 save_post 更新项目，故本模块在 load_post、较晚的 save_post 才记录。只取回调路径与当前文件一致、根目录确实包含该文件、具名且已载入的项目。忽略未保存、保存副本到其它位置和失败操作。注册时不推测现有项目，不读历史文件，不检查磁盘路径是否存在。

根目录按本机路径规则归一化、去重，显示名和原生历史比对用的原始文件名仅存进程内。每个根只保留最后一次记录，原生历史淘汰后不回退旧文件。逐次记录、绘制及点击均限制 recent_files 数量，零即清空。绘制和点击都通过只读 WindowManager.axismeld_recent_index(filepath) 取得精确历史顺序，剔除不在原生范围内的文件，包括原生清空及移除缺失文件的结果。无需额外清空处理器。脚本注销移除回调并清空记录。

## 点击行为

列表显示项目名和最后文件名，过长的名称保留首尾，中间使用省略符。完整目录仅显示在悬停提示，避免长路径撑宽主菜单。同名行以序号区分。菜单按钮仅携带本次记录的临时令牌，文件重存、记录替换或清空后旧令牌失效。点击必须交给 wm.open_mainfile 的 INVOKE_DEFAULT，显式传 filepath、display_file_selector=True 和 axismeld_project_preselect=True。wm_files.cc 原版选择器初始化会无条件使用最近文件首项，配套原生修改仅在本次隐藏标记为真时保留给定路径，并在选择器初始化时再次拒绝已移出历史的文件。其余操作仍按原生默认。保留未保存提示、脚本信任、文件浏览器选择及取消，不传 use_scripts 或 load_ui，不走直接执行的 project.open_blend_in_project。

集中验收留意同名异根、同根另存、保存副本、历史条数设零、清空旧菜单、在未保存提示期间移除记录，以及从列表非首项进入浏览器后取消。

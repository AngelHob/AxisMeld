# 文件菜单的项目窗口与项目归属

Maya 2026 的 `FileMenu.mel` 和 `defaultRunTimeCommands.mel` 分别调用 `projectWindow`、`setProject ""`。`projectWindow.mel` 管理项目和文件规则。`setProject.mel` 允许在不打开场景的情况下选择目录、打开其中的 workspace.mel，缺失时另行询问是否创建默认项目。

## 本机入口与边界

- `maya.common.file.project_window` / `ProjectWindow` / `file.project_window` 直接调用 `screen.project_settings_show`。源窗口有效、界面未锁且原生 poll 通过才可用，无需三维区。顶栏与热盒共用一个分发函数，来源确认和热盒释放由文件菜单调用层负责。调用会改变窗口上下文，此后不再访问源区域。
- `screen_ops.cc` 打开原生 PROJECT 窗口。`space_project.py` 按当前文件显示已关联项目的设置，或显示原生的保存文件、新建项目、打开项目内文件等选择。仅打开窗口不触发上述操作。原生 `TOPBAR_MT_project` 的 Settings 已是同一操作，不再另挂一份。保留 Project Tools 下的 `file.project`（`TOPBAR_MT_file_project`），仍可由用户选择打开另一项目内的 .blend。
- `maya.common.file.set_project` / `SetProject` / `file.set_project` 保持禁用并解释打开其它项目的路径。`rna_blender_project.cc` 的 root_path 只读。`bl_operators/project.py` 从文件所在目录逐层查找 .blender_project/project.toml，原生界面没有独立打开项目目录或 .blendproject 的命令。新建只允许已保存且无项目的文件选取父目录，确认后立即写入配置。打开项目内文件会替换当前场景。均不作为设置目录的快捷动作。也不调用 project_clear、project_init、内部加载函数或切换工作目录。

[Super Project Manager](https://github.com/PidgeonTools/SuperProjectManager) 涉及创建目录及保存文件，[Landfall](https://github.com/lucafrancescoorlandi/landfall) 提供另一套工作区和文件浏览行为。两者均未引入。

后续手验覆盖未保存、已保存无项目和已有项目三种状态，从顶栏与热盒打开后直接关闭。确认当前文件、项目归属和脏标记不变，设置项目始终不能执行。

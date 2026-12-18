# Maya 2026.2 多切割预览跨工作区

独立观察未复制的预览，供 workspace-preview33 对照。只用一次性进程的 General → Modeling - Standard → General。Maya 安装目录 scripts/startup/buildViewMenu.mel 第 29–30、97、195–196 行给出工厂名称、查询与切换命令。采用计时器空闲阶段调用 workspaceLayoutManager，不改项目、读入布局或重置偏好。

复用 axismeld_maya_knife_duplicate 的新场景、建模工具包来源检查、真实悬停和三击。在首个 Ctrl+D 发送前退出原流程。确认三次 PointCmd、零 Slice、同一未切四边面和三角面后再换页。每次换页丢弃旧控件，等待实际布局名和可见视图稳定，先取工具、焦点、选区、历史、UUID、坐标、边及有向面环，不给离开页发鼠标或按键。返回后重新绑定原面板或唯一可见面板，单独记录恢复焦点后的状态，再投递一次普通 Q。保持原状和提交折线都是可观察结果，按阶段记录，不预设 Maya 会保留刀线。遇未知几何、场景变化、歧义面板或弹窗即停。

沿用私有桌面、全新 MAYA_APP_DIR 与项目、禁自动加载和原退出保护。保留旧启动器的 duplicate 观察槽，实际以 workspace、sentDuplicate=false 和各阶段事件为准。progress.json 可定位中断，result.json 仅代表观察内容，launcher.json 还需退出码零、有效采样且未取得前台。校验或授权弹窗不代答，超时不算整轮通过。不观察真实点击选项卡、复制后切换或撤销。

    python -I -B -X utf8 tests/python/axismeld_maya_knife_workspace.py --maya <maya.exe> --fixtures <主仓tests/python> --output <全新目录>

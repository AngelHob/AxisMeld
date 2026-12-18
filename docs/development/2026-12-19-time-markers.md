# 时间滑块书签入口

已有 2026-12-17-time-bookmarks.md 和 time_bookmarks.py 用普通 TimelineMarker 起帧和名称中的 [AM+时长f] 保存闭区间。保留已有菜单、普通标记、相机标记、预览范围恢复和 Alt+反斜杠。只接现有区间书签的缺失操作，不新增常驻控件或第二套存储。

依据本机 Maya 2026 scripts/startup/defaultRunTimeCommands.mel 第 25428 行起、maya/plugin/timeSliderBookmark 下 bookmarkButton.py 与 timeSliderBookmark.py 中 createBookmark、getBookmark、frameBookmark，按 [Maya 2026 热键表](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-30CACC9D-8FBE-4B85-8A8F-C5ADF32DDD4E) 接美式物理键位。仅限 Maya 时间轴正文。

|键|行为|
|---|---|
|Alt+T|用已有选段打开命名对话框|
|Alt+Shift+T|用本地默认名快速创建，右键时间书签同步提供。保留当前帧和选段，未模拟 Maya 随机颜色与跳到尾帧。|
|分号、单引号|上一条、下一条的起帧，沿用锁定可选范围|
|Shift+反斜杠、Shift+分号、Shift+单引号|将播放范围设为当前、上一条、下一条。当前书签按现有标记顺序取最后覆盖者，邻项按起帧严格比较并循环，同起帧取原顺序第一条。设置新区间不受旧播放范围筛选。|

沿用右键逐项设置和单步撤销，不另列三个同义范围按钮。快捷键通过 Dopesheet 非模态映射按需追加，不替换原生项。生成前排除当前编辑器与通用键图冲突，按键时让位给用户、插件和模态交互；沿用 Blender 的文本输入和重命名事件优先级。非 Maya 布局、普通摄影表、编辑器外、播放中、标记锁定时禁止相应新增写入。

待验英文和中文键盘、文字编辑、插件同键、场景切换、无选段、标记锁、重叠与同起帧、前后循环、跨负帧、仅跳帧保留重做、播放范围一次撤销、保存重开和普通 Marker 菜单。未运行或检查。

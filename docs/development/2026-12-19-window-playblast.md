# 窗口菜单的拍屏、渲染视图和输出窗口

Maya 2026 WindowMenu.mel 的 PlayblastWindow 和 PlayblastOptions 进入 performPlayblast false 和 true。Blender space_view3d.py 自带 Render Playblast 与 Render Playblast on Keyframes，底层都使用 render.opengl。保留 Blender 的原有两个入口。这里从顶栏或空格热盒发起同一组操作，不改渲染内核。

* 正文按当前会话上次启动成功的设置，缺省渲染视区动画。方格可选择仅更新所选物体有关键帧的帧。沿用 Blender 的补帧、图像序列、音频与视频输出规则。没有独立 Maya 编码配置。
* Blender 拍屏会写当前工程输出。两条路都先确认，给出场景、播放区间、帧步长、分辨率、格式、输出路径与覆盖提醒。按 Scene::playback_start/end 优先预览区间。多视图、路径无效、禁写、未保存工程的相对目录、渲染中及无视区时拒绝，在原生入口仍可按 Blender 规则使用。当前窗口、工作区、原视区和输出设置在提交时复核。只走 INVOKE_DEFAULT 的异步调用，不动输出、选区或场景配置，不做自动重放。仅关键帧不代表只写关键帧文件。
* 热盒的渲染视图和 Windows 输出窗口沿用顶栏的 render.view_show 和 wm.console_toggle。只在 Windows 提供后者。两者和拍屏都在热盒释放后检查原视区，命令和父级固定，选项不可换正文。渲染视图不触发出图。
* 已有“图像平面属性”通过 invoke_popup 打开，uiTemplateOperatorPropertyButs 在调用 draw 之前要求 WM_operator_repeat_check。提供无写入的 execute，仅认可本次已定位的已有图层。原生按钮仍负责相机属性写入和撤销。与[所选物体变换表](2026-12-19-attribute-spreadsheet.md)共用原生属性按钮撤销例外，仍禁止通过重放操作器写默认值。

开发完成后独立检查空目录内的短片段、仅关键帧与输出路径变化、取消、不触发渲染的渲染视图、Windows 控制台、相机属性单槽多槽与撤销。图形作业串行，整包长测另排。

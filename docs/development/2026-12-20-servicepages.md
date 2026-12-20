# R844 角色生成器、ReCap 与 Flow 的网页入口

> 此方案已由 [R861 移除云服务](2026-12-20-cloudretire.md)替代。保留历史依据，不再安排开启这些网页的测试。

Maya 2026 本机 paintEffects/buildCreatorMenu.mel 第 138–151 行对 Character Generator 和 ReCap 实际调用 showHelp 打开绝对网址。沿用 Blender wm.url_open，地址来自固定表，用户明确点击才使用外部浏览器。不传场景、选择、用户名或路径，不从工程或自定义架读取网址。菜单清楚标识外部服务。

- [Character Generator 官方说明](https://help.autodesk.com/cloudhelp/ENU/CharacterGen-Help/files/GUID-9DDF2CE2-0C58-4F5A-9B42-8B11ABA513F5.htm)给出产品入口，访问权限由 Autodesk 控制。仅打开首页。
- [ReCap 浏览器查看项目](https://help.autodesk.com/cloudhelp/ENU/RealityCapture-Cloud/files/recap_cloud_viewer.html)指向 Forma Data Management 与 Autodesk Drive，旧 recap360 页面无法确认。用原生菜单让用户选已发布文件所在的服务，取消不访问网络。
- Flow 的 Open Web Monitor 使用 [Flow Graph Engine Monitor](https://graphengine.autodesk.com/)；[官方说明](https://help.autodesk.com/view/MAYAUL/2027/ENU/?guid=arnold_for_maya_rendering_am_flow_render_monitor_html)说明浏览器也可访问。独立的作业创建和内嵌监控入口未被网页替换，不提交作业、不登录、不引入 SDK。

待验 BI-H01 覆盖顶栏与热盒、点击前无网络、选择和取消、固定目标、原菜单结构保持。

仅开发，交互验收随首版统一安排。

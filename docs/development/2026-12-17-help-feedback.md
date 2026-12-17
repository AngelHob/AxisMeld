# 帮助、API 搜索与图文反馈

## 入口

按用户截图从 AxisMeld 帮助菜单移除 Maya Help、Quick Tour、YouTube Learning Channel、Advance 标题、Autodesk App Store 和 About Maya。保留 Find、Learn、Support 分组、交互教程、Blender 帮助、脚本参考、服务与支持和诊断。在菜单展示时派生，不改 Maya 原始采集、用户原生 Blender 界面或外部扩展。Search 接入 Blender 的 wm.search_operator。查询规则见[原生操作器搜索](2026-12-17-operator-api-search.md)。

## 反馈流程

Support 下的 Feedback 直接打开说明和确认框。确认后由浏览器打开本项目 GitHub Issues 的独立新建窗口。使用 GitHub 本身的正文、图片粘贴、拖入、预览、登录和提交控件。Windows 在安装有受支持的浏览器时优先开独立应用窗口，其他情况使用默认浏览器的新窗口请求。GitHub 登录态由浏览器管理。

目标固定为 AngelHob/AxisMeld。只预填空白说明模板，网址不含机器、用户名、工程、路径、文件或剪贴板内容。程序不读取剪贴板、不复用崩溃授权、不要求仓库写入凭据，不自行上传。打开前明确说明这是公开仓库，粘贴图片即会上传，勿粘贴机密信息。用户在 GitHub 中预览并自行确认发布。参考 [GitHub 附件规则](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files)。

## 验证

保持原目录不变并验证展示集合和标题。检查中文与英文、未打开开发者选项时的搜索、取消反馈、浏览器启动失败回退。自动化只验证到发起窗口请求前的边界，使用替身记录目标和参数，不读取用户图片，不向公开库提交测试记录。真实图片发布保留为手工测试。

# 在另一台机器接续 AxisMeld

可以将下面的内容交给开发助手，或直接按[贡献者指南](../CONTRIBUTING.md)操作。[旧版提示词](https://github.com/AngelHob/AxisMeld/blob/d03a0feecd194fa154911e4f01d30f98e725040e/docs/CODEX_HANDOFF_PROMPT.md)仅作历史参考。

```text
接续开发 AxisMeld。优先使用中文，先核对仓库当前状态和任务范围。无需原电脑上的聊天、脚本、个人偏好或凭据。

仓库 https://github.com/AngelHob/AxisMeld
开发分支 axismeld/phase-2a。默认分支 axismeld/integration 保留较早代码，gh-pages 仅放下载、演示和反馈入口。
先查看 git status --short --branch、git remote -v、git log -5 --oneline，核对在线开发分支。已有未提交工作先辨认来源。
新环境按 CONTRIBUTING.md 操作。在个人主题分支工作，合并请求以 axismeld/phase-2a 为目标，不自动合并到默认分支、重置工作区或升级 Blender 上游。

先读 AGENTS.md、CONTRIBUTING.md、docs/ROADMAP.md、docs/CURRENT_ISSUES.md、docs/HANDOFF.md 和相关源码与测试。
当前主线见 docs/development/2026-12-20-interaction-map.md。先完成功能再逐项验证，开发阶段不启动 quickcheck、自动回放、编译、试运行和打包。保留 docs/development/2026-12-19-interaction-worklist.md 中原编号和待验边界。
Controls 预览的源码、校验值、已测内容及限制见 docs/compatibility/2026-12-15-controls-acceptance.md。手头的开发提交可能更晚，先查 docs/CHANGELOG.md 与 tools/testing_site/config.json。

当前优先补齐主页面、快捷键和热盒，再补建模。通道盒和层编辑器为上下两个常驻区，保留浮窗回并和原生控件。先读实现在何处共用，旧排期不代表当前仍缺。
简化 UI 时原有能力必须仍可访问。核对旧命令、编辑器、灰项、插件回调和鼠标修饰键，保留原生视图栏回退以及普通键位和其他编辑器行为。
修改热盒前阅读 docs/development/2026-09-14-hotbox-reference-contract.md。保留按键释放、取消、中心区、父子返回及四视图标杆。工具切换要检查几何结果和撤销，操纵器按住时不强制确认。
专业分工见 docs/development/2026-12-15-team-modules.md。UV 另线维护，保留对象和组件独立显示。Maya、3ds Max 格式与跨软件兼容最后统一处理，保留已有入口和 FBX 备用。建模灰项先查 Blender 现有能力，其次核对 GitHub 可最小集成的实现，最后才自行开发。
先更新设计再实现。进入逐项验收后按 docs/BUILD_AND_DELIVERY.md 使用匹配当前源码的独立程序和工程副本，记录提交、复现条件、失败、结果及未测范围。首个可用版本再做整包长测。Maya 布局存盘会清理有 UV 的本地可写网格接缝，勿使用场景原件。
先读 docs/development/2026-12-25-github-feedback.md。维护 docs/CHANGELOG.md，按 GitHub 反馈复现、修复并补回归。AI 验证通过再发布，旧手动清单仅作历史存档。
按当前协作者的权限提交到相应分支，推送后核对远端 SHA。发布由维护者处理。不要提交私人配置、客户场景、认证信息或 Autodesk 程序。
```

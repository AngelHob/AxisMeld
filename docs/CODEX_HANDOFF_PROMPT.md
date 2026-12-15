# 在另一台机器接续 AxisMeld

可以将下面的内容交给开发助手，或直接按[贡献者指南](../CONTRIBUTING.md)操作。[旧版提示词](https://github.com/AngelHob/AxisMeld/blob/d03a0feecd194fa154911e4f01d30f98e725040e/docs/CODEX_HANDOFF_PROMPT.md)仅作历史参考。

```text
接续开发 AxisMeld。优先使用中文，先核对仓库当前状态和任务范围。无需原电脑上的聊天、脚本、个人偏好或凭据。

仓库 https://github.com/AngelHob/AxisMeld
开发分支 axismeld/phase-2a。默认分支 axismeld/integration 保留较早代码，gh-pages 仅放测试网页。
先查看 git status --short --branch、git remote -v、git log -5 --oneline，核对在线开发分支。已有未提交工作先辨认来源。
新环境按 CONTRIBUTING.md 操作。在个人主题分支工作，合并请求以 axismeld/phase-2a 为目标，不自动合并到默认分支、重置工作区或升级 Blender 上游。

先读 AGENTS.md、CONTRIBUTING.md、docs/ROADMAP.md、docs/CURRENT_ISSUES.md、docs/HANDOFF.md 和相关源码与测试。
先执行 python -B tools/axismeld/quickcheck.py，失败时单独复测对应步骤。准备编译时按 docs/BUILD_AND_DELIVERY.md 获取根仓库 LFS、固定子模块与工具链。使用完整 Git 历史和全新的源码外构建目录。
Controls 预览的源码、校验值、已测内容及限制见 docs/compatibility/2026-12-15-controls-acceptance.md。手头的开发提交可能更晚，先查 docs/CHANGELOG.md 与 tools/testing_site/config.json。

当前优先验证 BAR 和 DOCK 的原生入口、个人配置、跨窗与多屏恢复。已具备页签组、浮窗回并、范围滑块和两行视图栏。勿把旧的排期当成缺失功能。
简化 UI 时原有能力必须仍可访问。核对旧命令、编辑器、灰项、插件回调和鼠标修饰键，保留原生视图栏回退以及普通键位和其他编辑器行为。
修改热盒前阅读 docs/development/2026-09-14-hotbox-reference-contract.md。保留按键释放、取消、中心区、父子返回及四视图标杆。工具切换要检查几何结果和撤销，操纵器按住时不强制确认。
专业分工见 docs/development/2026-12-15-team-modules.md。保持新增建模、骨骼、蒙皮和 UV 算法暂停，3ds Max 搁置。独立显示仍按对象生效。Maya 交换仅使用可信样例、本机授权程序和 FBX。
先更新对应设计再实现。记录复现条件、当前提交、失败用例、验证结果及未测范围。C++ 修改需重新编译，用新安装件运行针对性的事件测试。保留场景原件。
维护 docs/CHANGELOG.md。人工目录以 tools/testing_site/catalog.json 为准，沿用编号、顺序及已有记录。不要用旧导出器覆盖目录或让自动化替人勾选。
按当前协作者的权限提交到相应分支，推送后核对远端 SHA。发布由维护者处理。不要提交私人配置、客户场景、认证信息或 Autodesk 程序。
```

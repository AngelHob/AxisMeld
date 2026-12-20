# R861 移除依赖 Autodesk 云服务的功能与按钮

按最新选择，云服务条目从实际菜单和操作路径退出，取代[网页入口设计](2026-12-20-servicepages.md)。保留只读的原始 Maya 采集资料，不在可操作目录、搜索、快捷调用或本版开发分母里保留这些功能。

- 五个菜单集删去 Flow，连同 Flow Wedging 的创建作业、打开作业监视器、打开网页监视器。移除执行网址及显示特殊处理，不再导出这些入口。[Autodesk Flow Wedging 说明](https://help.autodesk.com/view/MAYAUL/2027/ENU/?guid=Bifrost_MayaPlugin_flow_wedging_wedging_walkthru_html)说明作业使用云服务。
- Generate 的 Cloud Services 分组、角色生成器和 ReCap 项目网页入口一起移除。删除项目位置选择菜单、网址、命令分派及原生热盒授权。入口曾指向[云项目](https://help.autodesk.com/cloudhelp/ENU/RealityCapture-Cloud/files/recap_cloud_viewer.html)和[角色生成服务](https://help.autodesk.com/cloudhelp/ENU/CharacterGen-Help/files/GUID-9DDF2CE2-0C58-4F5A-9B42-8B11ABA513F5.htm)。用户工作文件不变。工具架旧配置按精确 ID 兼容。
- 只处理服务依赖。保留本机点云、雕刻流量、粒子云、局部渲染、反馈、MEL 公开帮助和脚本参考。MotionMaker 运动生成在本地 CPU 运行，见 [Autodesk 技术问答第 7 项](https://www.autodesk.com/blogs/media-and-entertainment/ai-powered-motionmaker-for-animation-your-top-questions-answered/)，属于专用模型缺失，依前一个选择保灰。
- [绑定修复](2026-12-20-bindrepair.md)和[抖动缓存](2026-12-20-jigglelinks.md)的四个命令保留禁用，逐项说明限制。首版这五个灰项连同历史三个保留项不作已接入，云服务五个移除项也不作已完成。专业模块、UV 及文件兼容范围不调整。

MS-01、BI-H01、RET-03 分别补充菜单和搜索、热盒、旧工具架检查。见[交互预览实测](../compatibility/2026-12-20-interaction-preview.md)中各版本的实际覆盖。分离窗复用当前菜单目录，不能通过过期入口恢复移除的操作。

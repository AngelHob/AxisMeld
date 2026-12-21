# 0.1.2 · 可选的 NURBS Proto 曲线和曲面工具

## 来源与边界

[B 站演示](https://www.bilibili.com/video/BV1ii1bzgEHJ/)的简介指向[原视频](https://www.youtube.com/watch?v=PKO7Qxr5lqA)。公开预览帧显示早期 0.12.0 发布页、弧线、顶篷和斑马纹，未取得全片或语音。原作者链接为 [cekuhnen/blender-nurbs](https://github.com/cekuhnen/blender-nurbs)，插件名称 NURBS Proto，内核为 [NVIDIA USD BRep](https://github.com/NVIDIA-Omniverse/usd-brep)。它不替代 Blender 的网格、原生曲线、修改器和撤销栈。

沿用已有 Blender 曲线编辑、曲面生成和变换。补充需要精确边界、放样和加厚历史以及 STEP 交换的操作。只将已校验的 [v0.20.1 Windows x64](https://github.com/cekuhnen/blender-nurbs/releases/tag/v0.20.1) 作为可选扩展输入。官方版本说明标注 Blender 5.0 以上、验证过 5.2.1。AxisMeld 基于 Blender 5.4 开发版，以本分支运行结果为准。

- 插件源码 [4afc8fa](https://github.com/cekuhnen/blender-nurbs/tree/4afc8fa8564d950b3ce0bd0b4f5f42e61e4ba404)，[清单](https://github.com/cekuhnen/blender-nurbs/blob/v0.20.1/blender_nurbs/blender_manifest.toml) 声明 GPL-3.0-or-later。其[构建配方](https://github.com/cekuhnen/blender-nurbs/blob/v0.20.1/.github/workflows/kernel.yml)使用 USD BRep 3fd5b95、Eigen 与 pybind11。USD BRep 带有[独立的许可证和例外说明](https://github.com/NVIDIA-Omniverse/usd-brep#license)。上游发行包没有附齐所有第三方许可文件，不能据此直接宣称满足再分发条件。
- 官方压缩包 7,105,852 字节，132 个文件。内核是 Python 3.13 Windows x64 扩展。主程序不打包插件、不自动下载、不搜改现有安装和用户键位。仓库只含本地适配与测试代码。只在本地从原始包生成用户自用的独立安装副本，输入哈希、目标平台和版本必须匹配。现有同名安装需要单独保护。公开分发第三方包之前须另行备齐对应源码、修改说明、许可及依赖归属。

## 最小接入

1. 在兼容副本保留原生曲线、显示网格、历史和 STEP 操作，保持原有数据约定。去掉 5 处全局键图注册的 26 个绑定。细网格在 Analyze 面板内手动启用，默认不覆盖原生视口网格。保留菜单路径，不让 G、R、S、A、句号、F、Shift+F、Tab、X 和 Delete 等捕获普通建模操作。避免替换原生标题栏函数、强制重排工具栏或默认启动普通编辑曲线的模态拾取。增强选择可从插件页显式开启并切回原生。
2. 在已加载扩展时从建模菜单「曲线」进入 NURBS Proto 页，复用已有停靠逻辑和视区令牌。未装或停用时不显示失效条目。保留 Blender 的扩展管理、原有 N 面板入口和用户快捷键。面板名称在工作区交换中可保存，扩展不在本机时不触发安装或执行代码。
3. 验证官方压缩包和修改范围，独立配置注册并创建截面、放样、移点重建、加厚、STEP 写出与读入、保存重开和原网格隔离，另测实际视窗与按键。不将一次样例运行写成整个 CAD 工作流无损或已通过生产验收。

## 测试工程

只在独立工厂场景和已启用的私有扩展仓库运行 tests/python/axismeld_nurbs_proto.py。通过 preferences.addons 或显式模块名定位实际加载的包，确认扩展清单 0.20.1，避免自行注册、改键和安装。新建独立输出目录，保留 STEP、blend 与 JSON 证据。
使用两条四控制点的 NURBS 直线截面放样矩形，改动驱动截面控制点使宽度从 2 变为 3。通过依赖图与插件正式收敛入口完成历史重建，验证几何变化与来源。将曲面双向加厚为 0.2 的封闭实体，按选择以毫米导出 STEP，重新读入为独立精确对象。比较内核 BRep 的面数、尺寸、STEP 闭合标志与显示网格，核对工厂 Cube 的几何、变换和属性没有变化。保存、重新打开 blend 后重新取得对象并核对精确数据和历史关系。
在保存前后核查加载包、操作器、扩展菜单与插件按键，不允许发布版 26 个额外键项或常驻拾取。无界面会话可能没有 addon 键图，必须显式记录未核验；实际输入优先级、N 侧栏显示、模态竞争和交互撤销需要独立实窗验收。

## STEP 完整性保护

原 0.20.1 对测试实体报告 `surface is not a B-spline surface`，操作器仍返回 FINISHED 并写出空 STEP。导出器已有的偏移面验证可覆盖加厚历史的单面源。保留参数域、法线、距离、误差、均匀缩放及递归层级检查，只将 thicken 列为候选。不得从外观判断或把精确曲面静默降级为网格。

先在目标目录的临时子目录输出同名文件。若记录了遗漏、无实体及线框、输出缺失或出现不闭合的 STEP 边环，取消导出，给出对象名和具体原因。全部通过才用同卷替换提交。另用含合法实体和不可写出实体的混合选择验证旧文件内容与清理路径。保留上游 ID，原工程、偏好和插件目录不动。

三条弧形截面生成的顶篷会出现加厚支持面比截面参数域略宽的情况。仅当来源是单面加厚、支持面的参数域完整覆盖原曲面时，保留相同的 9×9 曲面偏移检验，同时对每条边沿参数取样并将投影限制在原域内，用原导出器的三维公差逐点比较。任何一处不满足时拒绝导出。该取样只验证代表点，不构成解析等价证明。重新读入独立 STEP 实体，检查闭合、面数和体积，另行验证存盘重开后的形状。

## 从原始包复跑

在 Windows x64 使用本机原始 0.20.1 压缩包。运行器只接收固定源文件，使用本次新建的用户扩展目录，执行前再次核对准备结果的摘要。每种用例使用独立目录，已有目录直接拒绝。图形用例沿用私有桌面并串行运行，不触碰正在使用的实例。结果由子进程退出码和对应的结束标记共同决定，细节见各自的 `events.log`。

```powershell
$program = 'D:/checks/AxisMeld/AxisMeld.exe'
$archive = 'D:/checks/nurbs_modeling-0.20.1-windows_x64.zip'
foreach ($case in 'workflow', 'canopy', 'events') {
    python -I -B -X utf8 tests/python/axismeld_nurbs_integration.py --blender $program --archive $archive --output "D:/checks/run-$case" --case $case
    if ($LASTEXITCODE) { throw "NURBS Proto $case" }
}
```

单独准备扩展时可用 `python -B tools/axismeld/prepare_nurbs_proto.py 原版.zip 新文件.zip`。在首选项中使用「从磁盘安装」并启用。先备份已有的同 ID 扩展，避免替换其他版本。进入建模菜单集的曲线菜单，打开 NURBS Proto，在侧栏选择命令。默认沿用原生点选。按需切换 CV 或 Hull，切回 Native 退出专用拾取。

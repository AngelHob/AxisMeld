# Windows x64 独立构建与交付

最初以 UnifiedTools 为基线。0.1.1 实例及校验值见[Windows 交付记录](../compatibility/2026-12-21-0.1.1-windows.md)。解决在新机器上缺少历次发布目录、工作树和本地脚本时无法重新完成交付的问题。复现目标是同一提交、依赖、配置与检查步骤。编译器和系统可能改变二进制字节。

## 设计

仓库入口 `tools/axismeld/windows_delivery.py` 使用 Python 3.11+ 标准库。所有输出位于源码外全新工作目录。失败留现场，不覆盖旧目录、安装或配置。源码与预编译库按 [构建说明](../BUILD_AND_DELIVERY.md) 获取。脚本不会联网、修改 Git 设置、提交或上传。

1. `build` 只接受干净的固定提交及匹配的 Windows 依赖子模块。检查 LFS、工具链和 CMake 配置，使用 Windows x64、Release、full + developer、拆分原生测试和捆绑 CRT。配置、编译、测试安装、原生回归和另一个全新候选安装各自记录退出码与日志散列。仅检查环境和仅配置可分开运行。
2. `package` 可独立接入同提交的外部清洁安装。用外部提供的 EXE SHA-256 锁定构建身份，核验构建回执，显式记录来源。外部安装无法单靠静态文件证明其编译过程。统一使用仓库现有原生审计器，将候选与已提交源资源、启动资产、许可、CRT 和共享程序集核对。拒绝旧包文件、个人配置及未知污染。只排除审计明确列出的缓存和开发文件。补齐 COPYING、双语说明、源码地址与全文件散列清单。
3. 全新暂存通过严格审计后写单根 ZIP 及单独的 SHA-256。回读先核对外部校验值，拒绝 Windows 路径别名、路径穿越、重复条目、链接和无效文件层级。完整解压并逐文件对比清单和归档，使用独立运行副本执行 Windows 产品身份、工厂启动和工具交接等 GUI 回归。保留原始解压目录。
4. `verify` 仅用同一源码、待测 ZIP 和来自可信渠道的 SHA-256 即可独立复核。无需本机 CMake 缓存、上一版 ZIP 或历史回执。结果按实测范围记录。未通过的步骤不得生成整体通过的摘要。

## 验证

先用旧 UnifiedTools 的独立副本、公开校验值和全新目录验证回读、候选打包及启动，加入错误散列、危险 ZIP 路径、来源不匹配和目录复用的负向测试。构建验证与历史候选回读分开报告。只有在不同机器上真实完成安装和回归才记录为跨机通过。

## 生产试用清单

沿用[公开目录分类](2026-10-12-test-catalog-categories.md)，从 PR-01 至 PR-10 依次覆盖独立布局、右侧栏、原生编辑器、菜单和热盒、书签、工具切换、真实跨屏输入、项目持久化、Maya 文件交换和移机回读。PR-11 验证工具架拖放、排序和跨会话保存。每项仅放入一个现有分类，提供前置条件和明确的观察结果。同步人工总清单和分类索引，保留原 504 项的公开内容、顺序和人工状态。十一项初始均待测。外部设备和未验证的软件环境不能用模拟通过代替。发布配置另行更新。

## 使用流程

在可信的完整 AxisMeld Git 源码根目录运行 PowerShell 7。先按[依赖及工具链步骤](../BUILD_AND_DELIVERY.md)获取固定提交、Git LFS 内容和匹配的 `lib/windows_x64`。把支持所选生成器的 CMake 和 CTest 放入当前进程的 PATH，也可给 `build` 传入 `--cmake` 的完整路径。默认使用 Visual Studio 18 2026，Visual Studio 17 2022 通过 `--generator` 显式指定。工作目录选短路径，位于源码外且尚不存在。 0.1.3 起还需按[内置 CAD 交付](2026-12-22-cad-delivery.md)设置 `$env:AXISMELD_CAD_INPUTS`，下面两条打包命令使用该目录。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$tool = 'tools/axismeld/windows_delivery.py'
$sha = (git rev-parse HEAD).Trim()
$root = Join-Path (Split-Path -Parent (Get-Location).Path) ('delivery-' + $sha.Substring(0, 12))
$build = Join-Path $root 'native'
$delivery = Join-Path $root 'package'
$tag = python -B -X utf8 -c "from pathlib import Path; from tools.axismeld import preview_version as v; print(v.tag_for(v.source_version(Path(v.IDENTITY).read_text(encoding='utf8'))))"

python -B $tool build --source $sha --work $build --delivery-targets
$receipt = Join-Path $build 'build-receipt.json'
$binary = (Get-Content -Raw -LiteralPath $receipt | ConvertFrom-Json).binarySha256
python -B $tool package --source $sha --work $delivery --binary-sha256 $binary `
  --candidate (Join-Path $build 'candidate') --build-receipt $receipt `
  --cad-inputs $env:AXISMELD_CAD_INPUTS `
  --tag $tag --rehearsal
```

上例是本地演练，不能制作公开安装器或发行。发行前先按[版本约束](2026-12-21-preview-version.md)提升 `source/blender/axismeld/intern/identity.cc` 中的版本，更新断言，并在已提交的干净源码上构建。核实最新公开版的标签与来源，获取对应标签及历史。新的发行候选必须使用全新打包目录。用下列命令代替演练的 package 步骤。

```powershell
$previousTag = (Get-Content -Raw tools/testing_site/config.json | ConvertFrom-Json).buildId
$previousSource = (git rev-parse ($previousTag + '^{commit}')).Trim()
python -B $tool package --source $sha --work $delivery --binary-sha256 $binary `
  --candidate (Join-Path $build 'candidate') --build-receipt $receipt `
  --cad-inputs $env:AXISMELD_CAD_INPUTS `
  --tag $tag --previous-tag $previousTag --previous-source $previousSource
```

从 0.1.1 起安装器使用 `AxisMeld-<版本>-Setup.exe`。发布前检查界面、命令行、清单、安装目录升级与卸载信息。成功后再把测试站的版本和下载地址指向新包。验证已发行的同版 ZIP 用下文的 verify，保留原有标签和附件。

- 使用 `build --stop-after preflight` 或 `build --stop-after configure` 可单独检查依赖或生成工程。每次另选新目录。六组原生测试和九个 GUI 回归无需下载 `tests/files` 的整套上游渲染样本。其他测试按其真实依赖准备。
- full 与 developer 预设之后显式开启 Windows CRT 打包、关闭仅适用于当前 CPU 的 Cycles 内核优化，验证 Release 配置及各项缓存。旧版开发缓存可能启用本机优化，需单独核对。完整默认构建包含独立启动器和翻译目录。
- 从本批其他流程接入时，使用 `--build-receipt` 记录的候选路径、编译安装日志、退出码和 EXE 散列。可传入 `--gui-receipt` 增补安装侧的完整回归凭据。来源不一致、缺失或多装文件都会停止。正式打包须同时传 `--previous-source` 与 `--previous-tag` 记录前一版的来源。
- 为核查已被后续编译替换的历史构建目录，`--rehearsal` 仅跳过原构建目录 EXE 的再次读取。保留历史候选、来源、日志、GUI 和归档检查。其清单与回执明确标记演练，不能发布。
- 交付文件位于 `release` 子目录。公开前须同时检查 `package-tools/package-receipt.json` 的 `STATIC_PACKAGE_PASS` 和 `summary.json` 的 `PASS`、`rehearsal=false`、对应 SHA-256 与全部 GUI 结果。只运行 `--suite` 指定的部分测试时结果为 `PARTIAL_PASS`。本地日志和回执可能含本机路径，只分发经审计的 ZIP 和校验文件。

### 另一台机器回读

从可信发布记录取得源码提交、ZIP 与 EXE 的完整 SHA-256。用对应源码运行以下命令。校验值来自独立的已确认记录，不从待测文件反算。需要 Windows x64 桌面会话、Git、普通 Python 3.11+ 和 PowerShell 7，无需编译器。

```powershell
python -B tools/axismeld/windows_delivery.py verify --work $freshDirectory `
  --source $sourceCommit --archive $downloadedZip --sha256 $expectedZipSha256 `
  --binary-sha256 $expectedExeSha256
```

记录机器环境、`summary.json` 和失败步骤日志。实际设备表现和跨机结果另行记录。

### Controls 后续开发者检查

2026-12-15 以 Controls 文档提交 `d03a0feecd194fa154911e4f01d30f98e725040e` 的完整工作目录及已有依赖，使用全新构建目录运行 `build --stop-after configure`。核对 361 份源码 LFS 和 1,260 份依赖 LFS，Visual Studio 18 2026、CMake 4.3.1-msvc1 生成工程通过。本次未触发完整编译。当时采用的临时标签规则已由 0.1.1 的版本约束替代。

### 早期 UnifiedTools 本机实测边界

独立 Git 克隆固定到 UnifiedTools 源码 `398610a153581288cb760ab631b81176549147e7`，依赖 `aa0c5db72fa9488bb685bdddbede780d19f483f5`。已核对构建范围 361 份源码 LFS 内容及 1,260 份依赖 LFS 内容。Visual Studio 18 2026、CMake 4.3.1-msvc1 在全新目录成功配置，未在该目录启动完整编译。

旧公开 ZIP 回读和原候选重打演练均核对 6,534 个文件、29 份许可和全部 880 份已安装 Python 脚本。两者均通过 Windows 标识、工厂启动和九组 GUI 回归。对比上游脚本差异后，重打清单从 156 项增至 158 项，补入 `bl_keymap_utils/keymap_hierarchy.py` 及 `bl_operators/__init__.py`。两份文件原包均存在，按统一行尾对比与源码一致。演练使用同一主机，不计作第二台物理机器通过。

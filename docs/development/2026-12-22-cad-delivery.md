# 0.1.3 内置 CAD 交付

2026-12-22 更新了 #16 的交付要求。Windows 安装版和便携版在离线环境都应直接进入 CAD Mode，不需要安装扩展、打开扩展仓库或写用户偏好。原插件兼容副本仅供历史验证。现有 Blender 曲线、曲面和多边形功能继续保留。

## 组成与位置

- 在 Windows 便携包的临时目录中加入 `<版本>/python/lib/site-packages/axismeld_nurbs/`。用随附 Python 3.13 的普通包结构保留原有相对导入和内核工作进程。安装器继续消费同一份 ZIP。CMake 安装树、原生脚本逐文件核对和用户扩展目录均不改变。界面注册、错误恢复及原扩展兼容见[运行时说明](2026-12-22-cad-runtime.md)。
- 使用 [NURBS Proto 0.20.1 Windows x64](https://github.com/cekuhnen/blender-nurbs/releases/tag/v0.20.1) 的 Python 模块、两份图标和一个 CPython 3.13 x64 二进制内核。与 [4afc8fa](https://github.com/cekuhnen/blender-nurbs/tree/4afc8fa8564d950b3ce0bd0b4f5f42e61e4ba404) 的源码逐文件核对，复用既有 AxisMeld 键位、选择、显示及 STEP 适配。移除安装清单，随包附变更说明及第三方声明，按需加载，不将源包和构建工具放在运行目录。
- 构建时一次性校验本地输入的大小与 SHA-256，拒绝未知输入。只处理校验过的归档。逐个相对路径生成文件，保留修改日期及原作者归属。运行目录文件排序后按相对路径和内容摘要生成一份指纹，写入该版本的源码锁定记录。打包、解压回读和运行后复核同一指纹。历史发布基于对应源码提交验证，旧版没有内置 CAD 的包仍可回读。
- 用已发布的 0.1.2 清单摘要识别受信便携版。已改动的文件继续按原有安全检查处理。旧版安装信息、便携配置、项目和外部扩展由原升级和回滚流程保护。

## 对应源码

在同一 GitHub 预览版附加独立的 CAD 源码包和校验值。包含原工程与内核构建配方、[USD BRep 3fd5b95](https://github.com/NVIDIA-Omniverse/usd-brep/tree/3fd5b9548d19aa8c12c29bc9637a96d42a06f8a5)、[pybind11 2.13.6](https://github.com/pybind/pybind11/tree/v2.13.6)、[Eigen 3.4.0](https://gitlab.com/libeigen/eigen/-/tree/3.4.0)、适配代码、许可证、构建步骤与完整 AxisMeld 源码提交链接。保留上游许可文件与第三方声明；用户可替换重建的原生动态模块，无需修改主程序。实际交付使用上游发行内核，不将本地重建的功能验证描述为二进制逐字节可复现。

## 验收

空白配置、离线、无扩展启动。验证进入/退出、工具和侧栏、未改全局快捷键、曲面放样、编辑后更新、加厚、STEP 读写、保存和重新打开、已有扩展共存。覆盖缺失依赖、已修改文件、额外文件、无效输入、旧版包读取和升级。安装与卸载只在隔离目录中进行。保留实际日志与待人工确认项。

## 离线准备步骤

按下表保存原始文件，归档改名时不要解压重新压缩。下载页和发布物在本机验证，使用时无需访问 GitHub。后续上游重新生成 ZIP 导致摘要不一致时，应先复核来源与差异。

| 输入文件及固定来源 | SHA-256 |
|---|---|
| [nurbs_modeling-0.20.1-windows_x64.zip](https://github.com/cekuhnen/blender-nurbs/releases/download/v0.20.1/nurbs_modeling-0.20.1-windows_x64.zip) | `90a61fe343e035cd755cf0272ec34c59d1539627d51b395d5029ff9f0295f834` |
| [blender-nurbs.zip](https://codeload.github.com/cekuhnen/blender-nurbs/zip/4afc8fa8564d950b3ce0bd0b4f5f42e61e4ba404) | `4849c271136d1aa219498d7cff867043bdf4cd1ad7e61f40b8c20728ea8b7e69` |
| [brep.zip](https://codeload.github.com/NVIDIA-Omniverse/usd-brep/zip/3fd5b9548d19aa8c12c29bc9637a96d42a06f8a5) | `542a430ff827946e0572e10b5db30bf0bfaf8cff40bec06c055b617a82b024ce` |
| [pybind11-2.13.6.zip](https://codeload.github.com/pybind/pybind11/zip/refs/tags/v2.13.6) | `d0a116e91f64a4a2d8fb7590c34242df92258a61ec644b79127951e821b47be6` |
| [eigen-3.4.0.zip](https://gitlab.com/libeigen/eigen/-/archive/3.4.0/eigen-3.4.0.zip) | `eba3f3d414d2f8cba2919c78ec6daab08fc71ba2ba4ae502b7e5d4d99fc02cda` |

1. 将以上五份输入放到同一个仓库外目录，令 `$env:AXISMELD_CAD_INPUTS` 指向它。
2. 在仓库根目录执行 `python -B -X utf8 tests/python/axismeld_builtin_cad_test.py`，确认带真实输入的用例没有跳过。CI 不下载这些文件。
3. 按 [Windows 交付文档](../BUILD_AND_DELIVERY.md) 生成候选树，在 `windows_delivery.py package` 阶段传入 `--cad-inputs $env:AXISMELD_CAD_INPUTS`。上传 CAD 源码归档及配套摘要时一并保留原生工程源码与相关声明。
4. 如需自行重建，在独立目录解开 CAD 源码包，按根目录 `README.txt` 使用对应版本的 Python 头文件、导入库及 CMake 编译。用独立便携版副本验证，保留发行文件不变。

## STEP 和 IGES 导出保护

上游 IGES 写入器会在逐体失败后继续写目标文件，之后才报告跳过的物体。内置 CAD 入口与 STEP 共用同目录临时写入和原子替换。只有整个批次没有报告失败且至少生成实体或曲线时才替换目标。STEP 额外保持已有的边环检查。失败时保留原文件、报告具体对象并清理临时文件。验证使用真实放样加厚实体、IGES 5.3 再导入、第二个物体注入导出失败以及目标文件逐字节对比。

## 0.1.3 本机重建

- 五份输入通过校验。运行目录共 143 个文件、19,135,698 字节，含 Python 源码、图标、原生计算内核与声明。测试逐个比对运行时及源码包内对应文件。分发使用上游 Windows x64 内核，SHA-256 为 `808fa33769e866f18b595d0af6f60e76578f7c99139eb58a9905eaa3b422d5b7`。
- 从独立归档编译 C++ 内核，使用 Visual Studio 18、Python 3.13、`-DCMAKE_CXX_FLAGS=/DEIGEN_MPL2_ONLY` 并显式提供 `BLENDER_PYTHON_INCLUDE`、`PY_IMPLIB`。升级 IGES 写入适配后复核归档中的 1,180 份上游文件与内核工程逐字节一致。
- 重建内核装入单独的程序副本，运行 `axismeld_nurbs_integration.py --builtin` 的 workflow、canopy 两个场景均通过。罩体体积 2.442822373，STEP 导回 2.442819689，原工程重开 2.442822373。此结果只覆盖本次工程，不承诺任意曲面精度。

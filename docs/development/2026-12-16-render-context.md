# 带界面同步渲染的上下文恢复

用户要求对照原生 Blender 修复此处崩溃。范围限定为渲染结束的资源清理和回归验证。保留原来的脚本 API、同步调用的完成语义、异步按钮、键位、后台行为以及所有断言。

## 现象和参照

- Windows，带界面，在主线程调用 `bpy.ops.render.render(write_still=True)`。使用默认立方体、96 × 96、透明背景、Cycles CPU、单样本。Focus 和 Layers 两版的同步调用在结束清理时触发断言，未进行任何层编辑操作。Vulkan 和 OpenGL 均能复现。普通界面作业和后台路径通过。
- 独立运行官方签名的 Blender 5.3.0 Windows 发行版，8 个对照均成功结束。AxisMeld 固定在 5.4 Alpha 提交 `754ebe3c4b4e1402a159df6e1e58823cc93ef887`，发布构建保留断言。版本与编译选项不同，另以未修改的同基线构建作对照。
- 该基线的 `source/blender/render/intern/engine.cc` 在销毁离屏渲染资源后，先前窗口的 GPUContext 可能早于配对的 GHOST 绘图上下文重新激活。Vulkan 的 VKContext::activate 和 OpenGL 的 GLContext::activate 都要求两者对应。
- 参照原生 `source/blender/gpu/intern/gpu_context.cc` 的 `gpu::GPU_destroy_secondary_context`，先保存当前上下文对，切换后释放临时资源，依次恢复 GHOST 与 GPU。窗口管理器在系统启动时注册同一 GHOST 系统。原有 DRW 的释放及重激活仍包围整个清理过程。

## 同基线复现

使用 Visual Studio 18 2026、Windows x64 和依赖提交 `aa0c5db72fa9488bb685bdddbede780d19f483f5`。独立提取上游提交的原始文件并逐个核对 Git 对象散列和运行所需的 LFS 内容。CMake 开关包括 WITH_ASSERT_RELEASE、WITH_ASSERT_ABORT、WITH_CYCLES_NATIVE_ONLY、WITH_WINDOWS_BUNDLE_CRT 为 ON，WITH_BUILDINFO、WITH_GTESTS 为 OFF。构建 Release 的 ALL_BUILD 后安装。不要使用 AxisMeld 兼容界面代替原生对照。

对每一份安装运行 `python -B tests/python/axismeld_render_context.py --blender <程序路径> --output <新证据目录>`。此脚本会启动六个独立进程。旧构建可能在同步调用阶段退出。使用临时场景与隔离桌面，不加载个人启动文件。逐项退出码、回调、重绘证据、输出像素和两份构建配置的结论见[对照与验收](../compatibility/2026-12-16-render-acceptance.md)。

## 修改与验收

完整上下文对直接复用原生销毁函数。保留无系统上下文的提前返回及只有系统上下文时的释放。清理后置空引擎指针，避免二次释放。不动其他引擎创建、绘图、启用与停用代码，不修改渲染参数或用户配置。

使用独立桌面和临时工程，覆盖旧版的同步失败、Vulkan 和 OpenGL、带或不带文件写入、正常按钮和异步调用、连续渲染、回调及实际输出。以程序退出码、断言、首帧像素、写盘和完成回调核对。复跑层编辑器、后台渲染、工作区、快捷键和窗口回归。测试只代表本机显卡、驱动与样件。

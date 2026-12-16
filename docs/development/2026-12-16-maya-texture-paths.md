# Maya 场景导回的外部贴图

Tide 07 的 MA 和 MB 能在独立 Maya 2026 进程中加载 2048 × 620 的铭牌。AxisMeld 导回两者后仍有图像节点，但像素尺寸为 0 × 0。Maya FBX 插件把相对路径写到临时子目录中的 FBX。验证完成后转换程序又将 FBX 移到上一级目录，Blender 导入器优先读取相对路径，结果多退回一级。

## 范围

沿用[场景交换](2026-12-15-scene-bridge.md)的可信来源确认、隔离进程、禁用脚本节点执行、180 秒限制和验证后发布。返向的临时 FBX 在目标目录内独占一个随机文件名，验证前后只换文件名。原生 MA 和 MB 的写出流程不变。继续以外部链接引用纹理，不打包整个场景引用的外部文件，不递归搜索磁盘，不扩大通用 FBX 导入器的查找范围。

独立进程不加载用户项目设置。Maya 2026 在这个用例中能把场景旁的 sourceimages/HullMark.png 解析到同级工作区，沿用原生解析。保留缺失文件、绝对路径、歧义及序列等特殊情况原有行为，不改写源文件。

## 验证

先用旧安装件测带纹理的 MA 和 MB，保留尺寸为零的反例。修复后用同一份脚本核对真实像素、路径、纹理链接、材质及工程重新打开的结果，检查原件散列及临时文件清理。随后把含 sourceimages 的工作区整体复制到独立目录，分别用 Maya、AxisMeld 重开，核对读取的路径和内容均属于搬迁后的副本。复跑既有单元测试和原生往返用例。外部贴图、UDIM、程序节点和复杂着色器的支持范围仍由 Maya 与 FBX 插件决定。

先运行 `python -B tests/python/axismeld_exchange_test.py`。在两个独立的后台进程依次运行 `tests/python/axismeld_maya_texture_blender.py` 和 `tests/python/axismeld_maya_exchange_blender.py`，设置 AXM_TMP_TEST 指向全新的测试目录，使用私有 TEMP、Blender 配置及本机已授权的 mayapy。首个脚本要求生成的 13 × 7 PNG 在 MA、MB 导回和保存重开后均能读取，第二个脚本覆盖原有的选择范围、中文路径、帧率和拒绝覆盖场景。

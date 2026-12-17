# Windows 分发构建与带断言构建分开

## 动机

本地增量目录的 Release 来自开发者预设，CMakeCache 中 WITH_ASSERT_RELEASE 和 WITH_CYCLES_NATIVE_ONLY 都为 ON。实际编译单元没有 NDEBUG。CMakeLists.txt 中 WITH_ASSERT_RELEASE 的上游默认值为 OFF。build_files/cmake/config/blender_developer.cmake 有意覆盖它以便诊断。配置名 Release 本身不能证明使用了分发设置。

40 万点临时网格以同样的代码连续建立三个高覆盖率点组。开发配置中单次遍历触发包装创建或释放约 0.6 秒。其间，BMesh 的临时 Python 数据层会调整全部点的数据。BLI_mempool_free 在没有 NDEBUG 时逐次从头查找块归属，随池规模增长可能放大耗时。夹具的选择、读编号与更新网格也会触发同样成本。须在同样源码和测试条件下分别测量，再判断影响。

## 边界

- 分发构建保留现有完整构建和开发者预设顺序，最后明确覆盖 WITH_ASSERT_RELEASE=OFF。保留 WITH_PYTHON_SAFETY、原生测试、CRT 捆绑、调试符号与跨 CPU 的 Cycles 内核配置。只改构建条件，不改 Blender 的内存管理、网格数据、选择语义或输入检查。
- 保留 --developer-asserts 作为独立构建入口，启用原有 Release 断言。两种配置使用不同的构建目录，记录配置、缓存摘要、命令行、完整安装与可执行文件标识。已有开发目录不切换预设，继续用它检测断言问题。
- 同一密集选择输入分别验证成员、时长、内存和撤销。数据回读、错误注入和依赖保护在两端都有效。分发包仍需正常的安装、覆盖升级、卸载、用户数据保护与抽样窗口验收。保留历史回执可读，不给已有文件补造新设置。

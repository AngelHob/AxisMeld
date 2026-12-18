# 面独显副本的身份与历史单测

把两份独立 C++ 校验迁入 Blender GTest，直接包含 view3d_axismeld_copy_intern.hh。测试使用内存数组和合成 UID，不读取 Mesh、Main、窗口或文件，不定义替代算法。

- 两个共享边的三角面。核对首角、绕序、边端点、角边映射、面偏移、三个隐藏域及单值标记。百万点只测编码长度，不分配大网格。
- 统计 hidden 读取次数，证明相同缓冲区的正反结果均复用。分别改变共享身份、版本、地址及单值模式，验证重新比对。用真实 ImplicitSharingPtr 管理初始强引用，确认缓存只保存弱引用，释放最后强引用可立即释放数据，缓存销毁后才释放控制信息。
- 在对象和网格 UID 同步消失时暂停，只有匹配步骤可重做。覆盖部分丢失、换网格、停用视图、错误分支、保留步骤、连续两份副本、一步多次增减和 256 条上限。

使用 WITH_GTESTS 并关闭 WITH_TESTS_SINGLE_BINARY，按 [Windows 构建流程](../BUILD_AND_DELIVERY.md) 构建 editor_masked_copy_axismeld_masked_copy_test，运行 `ctest -C Release -R "^editor_masked_copy_axismeld_masked_copy$" --output-on-failure`。该测试仅依赖 GTest 公共配置、blenlib 和 guardedalloc。视区登记、求值副本、绘制、吸附和真实撤销由独立应用测试覆盖。

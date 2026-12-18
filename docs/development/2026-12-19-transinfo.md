# 保持 TransInfo 平凡构造

build02.log 第 674–682 行指出 transform.cc:1604 实例化 MEM_new_zeroed<TransInfo> 时触发 MSVC C2338。transform_ops.cc:554 同样依赖此零初始化约定。

transform.hh 中新增的借用指针 axismeld_shift_extrude 自带默认成员初始化，因而 TransInfo 的默认构造不再平凡。仅移除该初始化器，保持与邻近指针及 AxisMeldSnapState 一致。两个分配点继续提供初始零值。Shift 挤出进入模态后仍由 transform_ops.cc 写入借用指针，WM 持有并结束其生命周期。无需更改内存管理器、断言、释放逻辑或变换算法。

由主线程重新构建确认，本候选未执行验证。

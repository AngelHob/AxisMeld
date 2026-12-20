# R870 显式声明建模与烘焙所需的原生类型

首轮 MSVC 编译在烘焙和曲线对齐时发现 ID_IS_EDITABLE 需要 LibraryRuntime 结构体及 LIBRARY_ASSET_EDITABLE 标记。三处新增的可写性判断直接包含 BKE_library.hh，不移除链接库保护。网格变换遍历 ModifierData 链表需要 BLI_listbase_iterator.hh 提供迭代器完整定义。使用 Blender 原生声明，保留修改器判定、可写性和交互。

同一编译批次的变换与软选择目标也按原有链表范围遍历，需要在各自的实现单元中直接声明迭代器。全局软选择的语言读取使用 BLT_lang.hh 的原生声明，不改默认语言及主题逻辑。

本轮只复跑受影响的检查并保留首次失败记录。

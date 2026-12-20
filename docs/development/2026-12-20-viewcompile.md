# R872 视窗与大纲编译依赖

本轮仅按 build-r865.log 已记录的 MSVC 编译错误处理。

- outliner_axismeld_parent.cc、outliner_axismeld_sort.cc、view3d_axismeld_camera_visibility.cc 与 view3d_placement.cc 的范围循环只看到了 ListBaseTIterator 前置声明。直接引入 BLI_listbase_iterator.hh，保留循环及其顺序。
- view3d_axismeld_hotbox.cc 和它包含的 view3d_axismeld_key_mark.inc 将固定 C 数组作为单参数 Span 使用。BLI_span.hh 的 std::array 构造不接受该类型。局部模板用数组引用推导长度，调用原生指针和长度构造，保留表的静态生命周期、内容、方向及选择条件。
- screen 已输出静态库。当前三个目标中没有 ID_IS_EDITABLE 或 BLT_lang_get 的报错，不为其增加无关依赖。

主仓只读，补丁供主线调度编译。

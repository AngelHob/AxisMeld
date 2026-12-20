# R871 网格编辑器编译修正

依据统一构建 build-r865.log 的 MSVC 诊断，限定 editors/mesh 和另行指定的 grease_pencil/axismeld_texture_mesh.cc。保留所有原断言、选择状态、键位和算法。

- add、walk、weld、loopcut 直接包含 BLI_listbase_iterator.hh，补齐 DNA_listBase.h 前向声明的迭代器。walk 用 !modifiers.is_empty() 保持任意修改器即拒绝。bisect 从 BLI_string.hh 获取 STR_ELEM。
- Knife 的临时事件按 WM_types.hh 的 wmEventType 显式转换鼠标按钮，保留原键图匹配。定向双击的深度拾取保留 int 输出和负值拒绝，X-Ray 三种原生拾取都使用 uint 输出，以共同的边界和活动对象检查收尾。
- 纹理轮廓的字节缓冲指针独立命名，避开 if 初始化变量延伸至 else 的作用域。浮点和字节阈值不变。

仅交补丁，后续由主线统一编译。

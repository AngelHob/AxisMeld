# R873 保留通道盒的驱动保护与显示层眼睛列限定

MSVC 编译指向 interface_handlers.cc 两处接口变化。LayerCollection 注册类型已是 StructRNA 指针，直接与 rnapoin.type 比较。显示层拖动仍只匹配本面板、此属性和对应来源。姿态通道在判断动作覆盖的驱动时通过 AnimData::drivers 的 is_empty() 检查，保留完整转义路径与动画曲线匹配。两个修正均沿用现版 Blender 类型。

本轮只复跑受影响的检查并保留首次失败记录。

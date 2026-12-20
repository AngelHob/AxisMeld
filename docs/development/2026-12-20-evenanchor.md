# R642 贝塞尔切线等长锁定

按 [Maya 贝塞尔锚点操作](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-E63BBAC9-6812-432A-8494-85740C5F658F) 单独添加 curve.axismeld_lock_tangents 与 curve.axismeld_unlock_tangents。原有 curve.axismeld_even_tangents 的一次性复制方向、准入和撤销保持不变。

复用曲线坐标编辑的 Maya 视区、活动基座、数据、播放保护，再要求单个编辑物体、无物体动画或修改器、叠加及手柄可见。仅接受可见的开放内点和循环锚点。任一隐藏选择、选中其他点类型或无效锚点使整批取消。未选点不参与。

锁定仅接受同为 FREE 或同为 ALIGN 的两根非零柄。单选一柄时保持对侧不动，选中中心或两柄时取局部长度平均。复用 Blender 的 dist_ensure_v3_v3fl 沿原方向调长，预判单精度误差及 ALIGN 反向共线。全批通过后只更新对应柄坐标和中心 f2 的 BEZT_FLAG_AXISMELD_EVEN 位。解锁无须长度和类型检查，仅清该位。已达目标的点可混选，全批无变化时禁用。使用 OPTYPE_UNDO 并统一通知，不重算整条样条。DNA 标志定义和变换期间的持续联动由外层集成。

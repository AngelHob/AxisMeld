# R566 动画层编辑器单轨混合顺序

## 使用范围

参照 [Maya 动画层排序](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Animation/files/GUID-57FE5E0F-54A8-4B08-AA07-7E5E908865B5.htm) 的中键拖动交互。实际操作为 Blender 活动物体 NLA 轨道移动，改变求值顺序。rna_animation.cc 的 NlaTracks 只有 new、remove 和 active；原生 anim.channels_move 依赖动画编辑器可见列表和已选轨道组，不能根据通道盒的一次拖动准确移动一条轨道。

## 调用

通道盒动画页的 Python 入口在释放时核对原窗口、页面、过滤与完整轨道签名，在源 3D 侧栏执行 anim.axismeld_track_move。显式参数为 obj_uid 十进制字符串、source_index、target_index、source_name、target_name、after。索引和前后均指底层 ListBase，显示逆序由界面层换算。C++ 核对 Maya 工作区、通道盒分类、物体模式、当前选中活动对象、场景和对象可编辑性、未播放且不在 NLA 微调模式，另核对两个位置的名称。源、目标或实际跨越的轨道锁定则拒绝。

## 提交

插入间隙为 target_index 加 after，源位于间隙之前时减一。越界、自身及无变化均取消。BLI_listbase_move_index 在找到目标后才解除原链并紧邻插入，不删除或复制轨道、条带和动作。与原生通道排序相同，活动及选择标志跟随节点，免写供调试用的 NlaTrack.index。成功后对对象标记 ID_RECALC_ANIMATION 并发送 ND_ANIMCHAN 与 ND_NLA_ORDER 通知。仅内部操作器承担一次撤销，Python 外层不额外推栈。

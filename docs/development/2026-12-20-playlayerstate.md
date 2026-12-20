# R547 显示层播放隐藏状态

## 数据与可见性

WindowManagerRuntime 按原始场景 session_uid 保存隐藏集合 session_uid 集合。相同集合跨场景独立，同一场景的多个视图共享。不持有 ID 指针，不改集合、场景、视图层、文件或历史。P 表示播放时的额外隐藏请求，暂停后原生可见性接管。显示层判定与播放期间的绘制由调用方实现。

## 接口

WindowManager.axismeld_playback_hidden(scene, collection) 只查当前窗口管理器与当前场景的记录，空表直接退出，逐行重绘不查集合树。axismeld_set_playback_hidden(scene, collection, hidden) 只接受当前场景下非根原件集合，按父链校验归属并去重，不借用其他场景同名项或实例引用。axismeld_clear_playback_hidden(scene) 只清当前场景。有效幂等请求也返回成功，只有状态改变才递增 revision 并通知 3D 视图重绘。查询和更新都不要求正在播放。

## 生命周期

WM 读文件通知清除旧值，保存文件保留。移除或替换场景与集合时按 ID 重映射清理，不把旧记录转移给不同 UID。撤销或重做通知时仅在存在记录的场景重新取实际集合名单，剔除无效引用和空项。保留身份未变的记录，不追踪名称，不为普通重绘构造整树缓存。

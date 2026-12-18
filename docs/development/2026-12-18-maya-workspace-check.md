# 多切割跨页证据离线复核

用仓库版 axismeld_maya_knife_workspace.py 和 axismeld_maya_knife_duplicate.py 实际摘要对照。只读独立试验的 result、progress、事件、截图与进程回执。场景须为工厂热键和单物体，先有三次实际悬停点击而无 Slice、复制或早交。General → Modeling - Standard → General 稳定后恢复焦点，直到单次 Q 前保持同一工具、选面、原形状及坐标。Q 动作中应按序出现 polySplit、落刀和选择工具，复核原 UUID、世界坐标、无向边及有向面环，单独验证历史中间网格。验证观察内容不代表进程正常退出，不代表像素级刀线连续可见或切页期间可继续编辑。

    python -I -B -X utf8 tests/python/axismeld_maya_workspace_check.py --fixtures <主仓tests/python> --root <layout01>

输出 JSON，0 表示行为与正常退出均成立，2 表示仅行为成立，1 表示行为缺证或不符。退出单独检查 launcher、shutdown 及弹窗，不能以动作完整代替正常退出。脚本与日志摘要用于追溯，未签名文件无法证明没有被整体替换。

Blender 候选应在工作区切换入口、原区域清理前标记挂起。screen_edit.cc 的 ED_region_exit 和区域退出会清 modal 的绑定，wm_event_system.cc 的 wm_tool_source 需要同一 area。保持既有销毁清理，切走期间不得调用旧刀具处理新视口的事件。仅当原窗口、场景、工作区、屏幕、区域与 region、编辑网格、模式和隔离身份仍相符时恢复原处理器和预览。不能以名称、鼠标下的区域或裸地址推断有效性。实际移除布局、切文件、模式或几何变更前须在原数据有效时安全结束，已有副本保留原历史。保留键位与界面焦点检查，Q 仍走现有交接。先验未复制，再验带副本的一步历史。

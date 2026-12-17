# M91 组件隔离下的鼠标环选

仅在私有桌面的工厂实例运行。同一窗口沿用 axismeld_panel_isolate_window 的等宽双视窗、相机投影和 BMesh 现场采集。使用默认 Blender 键位以避开 Maya Alt 导航。先查生效的 Mesh 键表，随后发送真实修饰键与鼠标按下和释放，核验登记的操作、种子边端点和选择结果。禁止用直接调用环选算子替代事件。

7×2 四边形平面，左窗通过 axismeld_restore_faces 排除第四列上下两个面，右窗完整。全程保留原始拓扑，原生 hide 均为假。缺口两侧竖边同时属于可见闭包，单看边可见性会漏掉跨面。检查水平中线沿环、下排竖边边环、下排面环，左右种子分别向中间延伸。每类同时在右窗取完整对照。另预选缺口上缘的外部边，按 Shift 切换未选中的边环应保留该边，普通替换应清除它。逐次通过原始顶点对、面环与闭包核对三域，记录活动项、历史、掩码、屏幕位置和前后状态。复位使用脚本，环选仅用窗口事件。

运行 python axismeld_isolate_loop_events.py --blender <exe> --fixtures <主树 tests/python> --output <新目录>。旧版另加 --baseline，要求旧版已具有组件隔离接口且在左窗复现整条贯穿。两种模式都设置 AXISMELD_TEST_ISOLATE_COMPONENTS=1。旧版基线匹配只证明复现，result.json 中 candidate_passed 只能在候选模式为真。不得沿用输出目录。监测前台及退出，保留二进制、脚本和公共夹具摘要，states.jsonl、events.log 与截图。未执行、选错种子或调度错误均失败。该验收不涵盖 Maya 键表、环切、撤销或非流形拓扑。

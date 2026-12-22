# #11 默认播放键验收

Maya 预设保留 Frames 中原有的 Space 播放项，默认停用。分别验证用户主动启用、改键、反向播放、优先级冲突与 Blender 预设。只使用隔离窗口的临时配置，不写用户偏好。

1. 在 3D 视口及时间轴分别使用 Alt+V 开始与暂停。暂停中与播放中均测试轻按和长按 Space，检查播放开始/结束回调次数，防止短暂切换被最终布尔值掩盖。
2. 物体与编辑网格轻按来回切换单视图和四视图。姿态、雕刻、蜡笔绘制和编辑轻按不切换播放，长按核对热盒模态，释放无残留。再用原生改名输入框确认可键入空格。
3. 更新 hotbox_events 的时间轴及禁用热盒路径，pose_hotbox 验证时间阈值、取消、外部播放变更、历史原生基线与用户和扩展接管。保留原生 Blender 的 Space 播放对照。

## Alt+V 在其余三维模式的分派

基线 0.1.2 的有效键图中，3D View 的 time.play_pause 只被物体、网格、曲线、曲面和晶格接受，Pose 使用独立骨骼操作器。雕刻、编辑骨架、蜡笔绘制和编辑等主模式没有对应播放入口。

保留这些原有处理和轮询。Maya 预设在 3D View 内容区键图末尾仅增加一个播放专用后备项，使用 time.play_pause 的配置，不给各原生图分发副本。限原先未覆盖的三维模式，排除文字编辑、其他编辑器、模态工具及重复按键。调用前确认有效主键仍存在且匹配，检查当前模式和共享图的优先绑定，用户禁用或改键后旧默认不接管。时间轴沿用已有操作器和范围，只将播放项的配置同步到 profile，不扩大到其他 Dopesheet 编辑器。单测覆盖默认、禁用、改绑、重复生成和冲突让位。

## 复跑

仓库根目录，先用 Python 验证生成表及冲突诊断，再由主线统一串行运行已重编程序。run.ps1 设置监测并调用 run.py，每批输出名必须未被使用。短测和姿态测试需要隔离的 Maya 初始布局，热盒综合测试使用原有工厂布局。不要把历史 --baseline 传给新版。

~~~powershell
python -I -B -X utf8 tests/python/axismeld_input_test.py KeymapTest.test_default_playback_space_is_inactive_even_without_hotbox KeymapTest.test_timeline_respects_playback_remap_disable_and_existing_owner PoseSpaceDiagnosticsTest
D:/AMrc/feedback943/run.ps1 playback1 dev playback_space:factory=0:geometry=30,30,1620,960
D:/AMrc/feedback943/run.ps1 playback2 dev pose_hotbox:factory=0:geometry=30,30,1620,960:AXISMELD_POSE_BASELINE=0 hotbox_events:geometry=30,30,1800,980
~~~

短测必须出现 8 条 PLAYBACK_CASE 及 AXISMELD_PLAYBACK_SPACE_PASS。姿态日志核对 24 条 POSE_CASE 及 POSE_HOTBOX_PASS。综合热盒须在保存、重开与键位页检查后出现 AXISMELD_HOTBOX_EVENTS_PASS。run.py 会匹配任意 PASS，需另外核对这些结尾，不能凭中间标志判断。

改实现前，针对默认停用项的四项 Python 测试中三项失败。生成表未停用原行，姿态诊断对两组有效冲突返回空。四个测试脚本通过 Python 编译检查。实现更新后复跑上述 4 项及新增的时间轴改键、停用与已有快捷键冲突检查，共 5 项通过。时间轴 15 项、视口导航 3 项也通过。实窗运行待主线核验。

## Alt+V 回归

tests/python/axismeld_playback_fallback_test.py 的 4 组检查覆盖默认与自定义按键、禁用、重复生成后播放项仍唯一、模式范围和冲突让位。另跑 axismeld_time_slider_test.py 的 15 项、axismeld_viewport_navigation_test.py 的 3 项及 axismeld_input_test.py 中时间轴改绑检查。原版隔离后台重载工作区键图与播放操作器，合并后的 3D View 在 15 个额外模式均匹配默认键。实际修改合并图中主键的 active 与 type、加入并禁用 Sculpt 自定义 Alt+V，后备分发均正确让位或恢复。此处核对键图与分发条件，播放回调和输入由独立实窗检查。

### 蜡笔绘制的先后顺序

蜡笔 Draw Mode 继承原生笔刷弹窗的裸空格，早于热盒和 Frames。仅在 Maya 预设的默认空格热盒下停用这条精确绑定，保留原键图项、原生笔刷选择器和 Shift+Space 资产架。换绑热盒或停用热盒时仍使用原笔刷弹窗。UV 编辑器的独立空格仅在其操作器能接收输入时占用 Frames。测试分别覆盖自定资产架、修饰键、热盒改绑和蜡笔绘制及编辑。

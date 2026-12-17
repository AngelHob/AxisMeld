# 时间滑块选区与播放范围

沿用[时间轴](2026-12-15-maya-timeline.md)、[范围滑块](2026-12-15-maya-range.md)和[逐帧导航](2026-12-16-frame-step.md)的布局与操作。新增行为仅在 Maya 主窗口的时间轴中启用。保留 Blender 的关键帧跳转、逐帧、步长跳转、播放按钮、循环选项、预览范围数值框和双端滑块。

## 对照

- 本机 Maya 2026 的 `scripts/others/TimeSliderMenu.mel` 将循环模式和设置范围放在时间滑块右键菜单。高亮时间范围可以独立于实际关键帧。根据 [Maya 2026 时间滑块](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Basics/files/GUID-827ED8CD-C6AA-4495-8B5E-2FC98C8D49EE.htm)，Shift 拖动同步移动当前时间，Alt＋Shift 拖动保留当前帧。
- 本机 `scripts/startup/hotkeySetup.mel` 的 Alt＋反斜线绑定到 `PlaybackRangeAnimStartEndNameCommand`，`defaultRunTimeCommands.mel` 中该命令读取动画起止帧。恢复范围与加载文件中保存的播放参数为不同命令。
- 本机同一份快捷键脚本的第 366–367、392–395 行及 `scripts/others/togglePlayback.mel` 定义以下导航键。已核过 AxisMeld 采用的 Industry Compatible 基础键表，时间轴及其通用键表未占用这些组合。

## 交互边界

1. 在顶部刻度尺按 Shift 左拖，松开时通过 Blender 的 `action.select_box` 选择该帧区间中的可见关键帧，反拖有效。Alt＋Shift 左拖不移动播放头。下方关键帧、标记及其它编辑器仍由原生事件处理。Esc、右键或失焦取消，原选区和原帧含子帧恢复。普通左键在刻度尺上清除高亮后继续原生拖帧。
2. 选区用临时高亮表示，按窗口、场景和时间轴区域隔离，不写入工程。范围含两个整数端点，在没有关键帧的区间同样生效。选择时不动场景和预览起止帧。
3. 时间轴右键提供“循环播放”和“将范围设为”。单次、往复、连续分别复用 Blender 的 STOP_END_FRAME、BOUNCE、INFINITE，另两种原生停止方式仍可用。播放范围可以取高亮时间、原生选中关键帧范围或动画起止帧。Alt＋反斜线关闭预览，保留原预览数值以便重新启用。
4. 保留原有右键操作和兼容布局。快捷键只增补 Maya 预设中空闲的手势，不替换已有用户绑定。复用原生场景、动画计算、关键帧过滤、撤销和回放，不改 Blender 内核。

## 第二批导航与兼容

| 时间轴内的按键 | Blender 原生操作 |
|---|---|
| 逗号、句号 | 上一个、下一个关键帧，复用 `screen.keyframe_jump` |
| Alt＋逗号、Alt＋句号 | 向后、向前一帧，复用 `screen.frame_offset`，不修改场景步长 |
| Alt＋V | 正向播放，播放中按下则暂停在当前位置 |
| Alt＋Shift＋V | 跳到播放起点，启用预览时取预览起点 |

六条均追加到 Dopesheet 键表尾部，由时间轴上下文判断是否接手。按键重复只允许逐帧和逐关键帧，不反复开关播放。若用户或插件已给同一键分配操作，交还原键位处理。在第二个主窗口验证高亮互不借用，播放范围和关键帧选择沿用同一场景的共享数据。

## 验收

- 普通 Python 检查键位增补、已有改键、选择端点、取消、双语菜单和原生模式隔离。
- 独立窗口用 `tests/python/axismeld_time_slider_events.py` 进行按键和鼠标回放，覆盖双向选区、保留播放头、取消、空段范围、重置、关键帧跳转以及切回原生布局。沿用 `axismeld_maya_timeline_events.py` 的隔离配置、事件模拟和截图目录。
- 本批没有复刻 Maya 的片段、音频或脚本节点范围解析。Maya 操作依据来自本机脚本与 Autodesk 文档，独立窗口测试结果另记。

首轮 1480×880 隔离窗口回放通过。截图确认第 30–60 帧之间有半透明高亮，关键帧和播放头保持可见，中英文右键菜单均保留 Blender 原有操作。该轮在追加六条导航键之前完成。

追加导航键后，`slider02` 的 1480×880 隔离窗口回放通过，退出码 0。场景自定义步长设为 3 秒时，Alt＋逗号及 Alt＋句号仍只移动一帧。覆盖播放与暂停、跳至预览起点、前后关键帧、临时将逗号改绑再还原、第二主窗口另选时间段并关闭。截图核对中文循环菜单五项和英文范围菜单的 65–74 帧空段。循环枚举核对了原生设置值，未逐种计时核验实际循环端点，未进行 Maya 与 AxisMeld 同步窗口对拍。

在仓库根目录执行，`$exe` 指向已同步当前脚本的可执行文件，`$out` 指向新的验证目录。图形测试串行运行。

```powershell
python -B tests/python/axismeld_time_slider_test.py
python -B tests/python/axismeld_input_test.py
python -B tests/python/axismeld_time_slider_events.py --blender $exe --output "$out/slider"
```

## axismeld_playback_events · 预览端点短时回放

单独的私有桌面回放从空白工厂工程启动，给立方体的平移 X 写入五帧不同姿态。动画范围为 1–100，预览范围为 21–25，6 fps，按帧播放。每轮通过时间轴右键的“循环播放”子菜单点选模式，Alt＋Shift＋V 从第 24 帧跳至 21，Alt＋V 开始播放。播放期间不手工设帧。

| 模式 | 必须观察到的真实帧序列 |
|---|---|
| 单次 | 21、22、23、24、25，自动停在 25 |
| 往复 | 21、22、23、24、25、24、23、22、21、22，再按 Alt＋V 暂停 |
| 连续 | 21、22、23、24、25、21、22，再按 Alt＋V 暂停 |

记录原始播放开始、逐帧计算后及播放结束回调和帧姿态。Blender 的单次模式到达末帧后可能再次回调末帧，保留原始记录，校验路径时合并连续的相同帧。暂停后检查帧号保持稳定、范围未变。脚本将窗口日志、菜单截图、逐帧记录和结果写到指定验证目录。

```powershell
python -B tests/python/axismeld_playback_events.py --blender $exe --output "$out/playback"
```

`playback01` 在 1480×880 私有桌面实测通过，退出码 0。三组路径与上表一致，逐帧位置校验通过。单次模式原始记录中第 25 帧确实出现两次，X 均为 1.0，未越过终点。往复和连续均在再次到达 22 帧时通过 Alt＋V 暂停，随后 0.45 秒内帧号保持不变。该用例不覆盖音频同步、跳帧播放和长时间循环。

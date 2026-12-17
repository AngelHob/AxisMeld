# 时间轴区间书签

本机 Maya 2026 的 scripts/startup/defaultRunTimeCommands.mel 第 25428～25485 行列出从时间选区创建、上一条、下一条和应用当前书签。Python/Lib/site-packages/maya/plugin/timeSliderBookmark/timeSliderBookmark.py 第 37～56、84～103、195～206 行给出选区、播放范围及按起帧循环导航。AxisMeld 现有原生标记是时间点，Shift 选区为窗口临时状态。

## 交互和保存

仅在 Maya 主时间轴右键新增“时间书签”，放在原循环和范围菜单上方，不增加快捷键。沿用 Shift 拖出的闭区间，显式创建时在起帧新建原生 TimelineMarker，名称使用 [AM+12f] 落地 格式记录含首尾的帧数。新标记保持未选中，不改已有标记。保存随场景，保留前缀的原生改名、移动、复制、删除仍有效，移动时保留区间长度。普通标记、绑定相机的标记和无效数据均不参与书签导航。标记原生功能会将新书签起点视为普通标记。不给已有标记自动附加信息。

- 上一条和下一条按严格早于或晚于当前时间的起帧跳转，首尾循环。开启锁定范围时只跳到允许的起点，跳转不改预览。
- 当前帧落在多个区间时使用标记列表中最后一个覆盖项。也可从按起帧排序的命名列表指定。应用时改原生预览范围，播放头在区间内则保留子帧，区间外则定位到首帧。沿用“将范围设为”中的套用前恢复入口。显式应用预览独立于导航锁定。
- 标记锁定时禁止创建。播放中、只读场景及兼容布局禁用书签写入。临时选段不因创建和应用书签而被替换。创建和修改预览按 Blender 原生撤销，单纯跳帧不增加撤销步骤。

## 名称约定与兼容性

仅识别半角 [AM+正整数f] 后跟一个空格和非空可打印名称。帧数限 1～2097149，首尾必须在原生帧范围内，不接受前导零、符号、全角数字、首尾空白。总长度不超过原生 63 UTF-8 字节，含前缀。相机标记始终排除。菜单只显示实际区间与用户名称，原生标记显示完整前缀。移除前缀即可退出书签，普通标记若主动改成完全相同的格式也会被识别。没有用户属性、附加记录或隐藏元数据。

早期开发版曾给 TimelineMarker 注册长度属性。检查 anim_markers.cc 的跨场景复制和 rna_scene.cc 的删除路径时发现附加属性存在共享和释放风险。正式方案只创建普通标记，避免这两条路径的风险，不修改内核。未发布的旧测试工程不自动迁移。

## 验收

用独立场景核对普通、相机、锁定、越界、重叠书签和负帧；保存重开核对区间。窗口验证真实 Shift 拖选、中文菜单、撤销重做和恢复预览。串行复测原时间轴与播放菜单。

## 复跑

在项目根目录运行，$exe 指向包含候选脚本的程序，$root 下使用新目录。三个窗口依次结束后再运行下一项。

~~~powershell
python -I -B -X utf8 tests/python/axismeld_time_bookmarks_test.py
python -I -B -X utf8 tests/python/axismeld_time_slider_test.py
python -B tests/python/axismeld_time_bookmarks.py --blender $exe --output "$root/bookmarks"
python -B tests/python/axismeld_playback_events.py --blender $exe --output "$root/playback"
python -B tests/python/axismeld_time_slider_events.py --blender $exe --output "$root/slider"
~~~

前缀方案的普通 Python 书签测试 8 项、原时间轴 15 项通过。开发后台临时放行布局检查，验证负帧、循环定位、旧目标拒绝、移动重开后闭区间、普通标记和相机绑定。独立后台实测原生锁定源禁止重复、改名、移动和删除，锁定目标禁止跨场景复制，解锁目标后复制和清空副本不影响原件。同场景重复后改名、移动、删除不影响原件，FULL_COPY 和 LINK_COPY 场景上的标记可独立改名。原生跨场景复制仅读源，源锁定本身不禁止复制到可写目标。

旧属性方案的窗口证据 time01 和 time02 不计入前缀方案的验收。前缀方案的窗口日志应含 BOOKMARK_CASE marker-prefix。

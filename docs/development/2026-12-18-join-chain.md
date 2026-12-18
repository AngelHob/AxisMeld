# M126 连续合并后整物体快速组的历史与重开

本例复核 M124 的末槽复用路径，不重复 M115 的活动物体分支和组件域验证。使用一个私有 Windows 窗口和一个独立后台重开进程，串行运行。采用独立复制分支，避免混入编辑模式历史。夹具只替换 direct.read 的外部解码，以自制文件头和传输数据交给真实 native_scene.load 生成来源回执与快速组。两个物体预设名称 Panel、Panel.001，记录副本是否复用了旧名。判断以槽号、实际对象身份和回执为准。

1. 保存初始 AB 快速集的来源、对象与网格会话 ID、原标签和清单。A 含一面，B 含两面，用自制逐面编号区分。A 保持活动，执行原生 Join，组应缩到 A 并换令牌。
2. 调用原生 object.duplicate 产生独立 D，占用 A 后方的旧槽 1。D 无原件回执。重新选择 A 和 D，仍以 A 活动合并，再次换令牌。全程只在初始场景显式推一次历史。
3. 三次 Undo 到 AB，三次 Redo 到二次合并，再三次 Undo 到 AB。每步从当前场景重取对象。比较原始目录、令牌与来源、槽标签、quick.members 顺序、几何标记和真实回执。省略临时选择状态的比较。
4. 将恢复后的 AB 另存，核对保存前回调没有把 B 槽写成缺失。在新后台进程禁用脚本重开，舍弃会话 ID，用原件回执、标签、面标记和可解析成员与最初状态核对。旧实现出现令牌或成员错误时保留诊断并继续采集能安全执行的历史和重开证据。操作失败或进程异常时停止。

运行 python -I -B -X utf8 tests/python/axismeld_join_chain.py --blender <程序> --output <新目录>。独立候选加 --fixtures <主仓 tests/python>。检查 result.json、states.jsonl、window/events.log、reopen/events.log 和 restored.blend。不读用户工程，不启动 Maya，不模拟按键。

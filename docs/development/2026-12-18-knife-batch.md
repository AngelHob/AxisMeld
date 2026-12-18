# 串行复核多切割、复制、切页和独显

从开发分支根目录用 Windows Python 3.11+ 运行。放在独立临时输出目录。与独显批次共享同一个会话锁，同一时刻只运行一个窗口夹具。目标程序使用独立配置。一次失败即停止，已有记录和旧目录保留。

```powershell
python -I -B -X utf8 tools/axismeld/check_knife.py --list
python -I -B -X utf8 tools/axismeld/check_knife.py --blender "$exe" --output "$work/quick"
python -I -B -X utf8 tools/axismeld/check_knife.py --blender "$exe" --output "$work/all" --all --reuse "$work/quick"
```

- 默认做三点预览中复制、取消刀线、直接点击建模预设和关闭浮窗。--only 后接一个或多个案例。--all 共 42 项。检查 [18 个刀具事件](2026-12-18-knife-evidence.md)、[7 个工作区交接](2026-12-18-knife-workspace-audit.md)、[4 个窗口保护场景](2026-12-18-knife-window-audit.md)及另 13 个独显、选集、鼠标和多窗边界。X-Ray 拆成立即与刷新两次启动，案例数与进程数不同。和 check_isolation.py 的 61 项按不同目的独立运行。
- `--group window-safety` 可单独运行已占用目标页、首次建模预设、已使用建模预设和另一窗口调整与重复命令。前三项分别核对屏幕 ID、后台恢复队列及面隔离中的原刀。最后一项只检查入口，避免让旧程序在预览中真正回退历史。另有独立长测 [axismeld_knife_soak.py](2026-12-18-knife-soak.md)，使用同一进程连续操作，轮数不计入这 42 项。
- 每项使用真实测试脚本，核对原始回执、版本、参数、退出和证据。沿用独显批次的运行时脚本摘要、唯一输出和逐项记录。刀具和工作区复用各自的离线验证器。附加用例检查启动记录、模式、样本数和对应行为，记录结果、事件、阶段、图像摘要。只复用自己可信目录中同程序、同运行时、同脚本和参数、证据仍一致的成功项。失配只重跑对应项目，共用驱动或程序变化时重做该批。新报告逐项记下实际证据目录。旧报告缺项、失败、删除或修改后的结果不得算通过。
- 这组测试向隔离程序投递界面事件。没有声称使用物理键盘或手工确认颜色和图标。列表中无 Autodesk 进程，不修改工程或系统级偏好。

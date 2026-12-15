# 按下一工具键保留编辑 · Windows x64 试用验收

2026-12-15 · [预览包](https://github.com/AngelHob/AxisMeld/releases/tag/axismeld-2026.12.15-tool-handoff-preview) · [运行与键位](../development/2026-12-15-windows-pilot.md) · [Maya 2026.2 实测](2026-12-15-maya-tool-comparison.md) · [验证快照](2026-12-15-tool-handoff-preview-snapshot.json)

## 本次交付

- [程序与脚本源码](https://github.com/AngelHob/AxisMeld/tree/85b1810765452211f6b63117b9cb50f4d750f1eb)。Windows x64 重新编译，保留 Blender 默认键位。启用 AxisMeld Maya 2026 后，在 3D 视窗内容区直接按目标快捷键。
- [窗口管理器](../../source/blender/windowmanager/intern/wm_event_system.cc)按真实快捷键识别新工具。可提交的旧编辑先用自身的确认动作收尾。原操作结束并处理完撤销后才派发目标键。举例而言，移动中切换到倒角后，按 Esc 只取消倒角，撤销一次才回到移动前。
- 已移除旧工具对固定目标命令和变换类型的依赖。空操作、专用输入和手势结束方式仍由掌握该状态的操作决定。保护文字、导航、其他编辑器和 Blender 预设。详见[设计与限制](../development/2026-12-15-tool-handoff.md)。

## 复测

| 范围 | 记录 |
|---|---|
| 底层与脚本 | 原生 CTest 4 组 152 项，Python 40 组 440 项，后台 RNA 31 项通过 |
| 窗口 | 安装版通过 17 组窗口事件，另测导航、视角锁定、操纵器。两份解压版各复测 5 组，含下列 73 项和工具修饰键 |
| 新交接 | [23 项](../../tests/python/axismeld_tool_handoff_events.py)含运行时注册工具、按名称和序号切换、直接倒角、停用或无效目标、法线、体素大小和曲线。[13 项](../../tests/python/axismeld_gesture_handoff_events.py)含框选加减、套索、二分与空手势 |
| 既有工具 | [多切割 9 项](../../tests/python/axismeld_knife_return_events.py)和[切换 28 项](../../tests/python/axismeld_tool_switch_events.py)，含连续切换、逐步撤销重做、表达式输入和环切悬停 |
| 对照 | [逐项数据](2026-12-15-maya-tool-comparison.json)包含 36 组双端场景、16 次 Maya 单点补测和 6 对仅 Maya 的创建工具。直接按键在有效切线、松开后的变换和保留选择方面相符。左键未松、只落单点、空闲手动回车有差异 |

## 软件包和文件恢复

- 安装、打包、解压、匿名下载与静态复核覆盖 6534 个发行文件及 156 个指定资源。校验公开 ZIP 与配套校验文件，确认主程序和已测构建一致。
- ZIP SHA-256 `02f970918f42ff68b13fff166d036b16ffef6c925e4e13534506908c76931c32`
- EXE SHA-256 `411498fc373c23c3489a32db849509b454ee5a1708dc4a7ed46ed3e02fe66e3c`
- [跨版本工作流](../../tests/python/axismeld_production_workflow.py)分别用安装版和匿名回读版运行。每次使用 6 个独立进程，从上一版创建的场景开始。核对 103041 顶点、102400 面、两套 UV 和 24 个共享网格的对象。撤销重做后核对手动保存版、上一份备份和定时保存版。两次实际触发分别为 60.038 秒、60.194 秒。干净配置默认启动为 Blender。
- [公开测试页](https://angelhob.github.io/AxisMeld/)通过 14 项浏览器检查，匿名回读 6 个资源与发布分支逐字节一致。483 项中当前 466 项，历史 17 项。既有人工标记 47 项，当前 45 项。新增 TH-01～08 仍待人工检查。

## 试用限制

保持新快捷键立即接手，拖动中与 Maya 的行为有差异。未改几何算法。不能把已验证的原生处理扩展为对所有第三方模态、点击工具栏、输入设备或真实工程的保证。仍是 Blender 5.4 Alpha 基线，使用项目副本。较早版本默认 FBX 回读简单静态样件时有面角边索引诊断，本轮未改或重新验证文件交换。

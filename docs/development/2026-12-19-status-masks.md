# 状态行选择遮罩与变换选择锁

Maya 2026 的 statusLine.mel 在撤销组后显示 maskField、选择模式、类型遮罩及 lockSelectionIcon。buildMaskSettingMenu.mel 和 setSelectMode.mel 给出分类。先保持紧凑状态行，用一个带实时状态的下拉和一个变换选择锁，均可右键收纳。旧视图标题栏、状态行逐个按钮及 Blender 类型显隐面板保留。

- 遮罩从当前窗口的目标 3D 视图区读取。选项经已有菜单命令和原生 show_object_select_* 位执行，保留当前选择及渲染状态。只通过显式入口切换物体/组件模式，支持物体与网格编辑。编辑状态按 Blender 当前的点、边、面或混合选择显示。曲线、曲面、晶格使用已有编辑控制点操作。
- 物体态提供所有、骨架、网格、曲线与曲面、晶格与曲线、点云/体积/毛发、相机/灯光。按 Maya 场景用途排列，菜单写明实际类型。没有捕捉优先级和类型混选的隐式转换。展开详细类型时复用 Blender 原生 Selectability & Visibility 面板。使用原拾取预设的恢复逻辑，原生手动变更后旧恢复点失效。
- 变换选择锁按 selectPref -xformNoSelect 区分 W/E/R 与 Q。只锁 Maya 交互下的选择手势，不冻结对象、不改场景或工具架配置，默认关闭。状态行直接使用窗口管理器状态。
- 微调、Shift 拖动复制和挤出的 Python 调用读取 WindowManager，其 RNA 字段原放在 Windows 集合中，且集合函数没有 prop 局部声明。将这三个会话开关移到实际的 WindowManager，保留现有回调和默认值。
- 功能开发阶段不执行验收。后验窄屏、中文、右键收纳和恢复、多窗口捕获、遮罩恢复、隐藏类型、混合域、手柄、选择锁和已有键图。

# 主页、驱动器编辑器和视图层

## 复用现有入口

在 Windows 原始 AppHome 行提供“主页（启动画面）”，直接使用 Blender 的 wm.splash。模板、新建、打开和最近文件由 WM_MT_splash 或首次配置页处理，沿用原有首选项。只搬动 AxisMeld 帮助里的启动画面，保留 help.splash 的原生标识和 Blender 原生菜单，避免在两个一级菜单新增同一项。热盒仅传固定命令，近期项目路径不进入快照。

Animation Editors 中的 ExpressionEditor 对应 Blender 的 screen.drivers_editor_show。它在 screen_ops.cc 中建立原生驱动器编辑窗口。菜单明确名为“驱动器表达式编辑器”，用于查看和编辑 Blender 驱动器，保留曲线编辑器原有入口。没有 MEL、任意脚本运行或驱动器格式转换。

Rendering Editors 中的 RenderSetupWindow 对应“渲染设置（视图层）”，使用原生 Properties 的 VIEW_LAYER 页签。保留 RenderGlobalsWindow 的 RENDER 页签，前者管视图层和通道，后者管引擎和采样。优先使用本窗口或场景和视图层都与来源相同的子窗口，跳过锁定、搜索中的属性编辑器。没有合适位置时沿用新建单区域窗口的处理。不会建立图层或更改渲染开关。灯光编辑器使用单独设计的原生多行灯光属性窗口。

## 上下文与边界

顶栏和空格热盒按原始 ID 与运行时命令成对映射。固定行和父级都要匹配。热盒结束并释放输入后才打开窗口或弹出菜单。渲染页的延迟操作还须匹配原目标。驱动器和启动画面不依赖原视图是否存在。灯光编辑器从来源三维视图读取当前视图层。无需增加快捷键、加载库或改变默认启动界面。

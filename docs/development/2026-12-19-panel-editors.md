# Panels → Panel 的节点、脚本和形态键编辑器

Maya 2026 的 buildPanelPopupMenu.mel 通过 -rp 替换当前面板，buildDefaultSceneUI.mel 分别创建 hyperShadePanel、nodeEditorPanel、scriptEditorPanel 和 shapePanel。沿用 2026-12-18-panel-maps.md 的当前区域切换、松键后来源复核、原生编辑器历史和返回按钮，不动 Windows 菜单和已有三维视窗面板分组。保留四个行 ID，不生成工作区、窗口或新数据。

| 原热盒行 | 本次界面 | 范围 |
| --- | --- | --- |
| Hypershade | 材质着色器 | 活动物体已有材质，进入 ShaderNodeTree 的 OBJECT 上下文。不改世界、固定节点、嵌套节点组或其他类型节点页。 |
| Node Editor | Blender 节点类型选择 | 只列几何节点、合成器，分别打开 GeometryNodeTree、CompositorNodeTree。不模拟通用依赖图，不重复材质入口。 |
| Script Editor | 文本或控制台选择 | Blender 文本编辑器、Python 控制台二选一。不载入、执行文本，不接 MEL。 |
| Shape Editor | 形态键编辑器 | 当前物体已有形态键时显示 Blender 摄影表的 SHAPEKEY 模式，提供现有形态键通道。没有 Maya 目标组管理能力。 |

原生 area.ui_type 只有 DOPESHEET 与 TIMELINE 两个摄影表子类型。依照 space_action.cc 和 rna_space.cc，先切 DOPESHEET 再切 SpaceDopeSheetEditor.mode，保留已有不同模式的动画页。对当前区其他节点树和固定节点页采用与 Asset Browser 类似的保护。选择器松键后使用本机弹出列表，点击时复核来源、工作区和目标空间。不可用项显示灰色。现有面板工具仍可主动切换子类型。

待验。中英文分别观察热盒四行，检查松键后几何与合成、文本与控制台各自落在源视区。已有世界、固定节点、其他动画历史、布局锁定和弹出后切页均不得误切。材质与形态键分别在有、无数据时检查可用状态，切回 3D 比对原区域视角和左右视区，检查没有新建材质、形态键、节点树或脚本，不执行现有文本。既有独立窗口命令和原生面板分组应仍可用。本次未进行验证。

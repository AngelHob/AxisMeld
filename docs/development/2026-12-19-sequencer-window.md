# R11  视频序列编辑器独立窗口

主菜单和空格热盒 Windows → Animation Editors 的固定行
`maya.common.windows.animation_editors.camera_sequencer` 对应 `SequenceEditor`。
复用窗口动作表中的接线机制，命令为 `editor.sequencer`。只在这条原行提供该命令，
原生热盒固定行校验与命令许可同时增加，图标沿用 SEQUENCE。中文按实际编辑器命名，
提示保留当前面板。这里提供视频预览与剪辑，不提供 Maya 摄影机镜头管理。

热盒沿用松键及来源窗口复核，菜单和热盒都调用已有 axismeld.open_editor 的
SEQUENCE_EDITOR 分支。它只操作新建的独立单区窗口，Maya 界面沿用序列与预览组合。
不增删片段，不设置渲染摄影机。原位切换继续用 R9 的 panel.camera_sequencer。
窗口菜单下的 Rendering Editors 曾动态补入同一个开窗动作，正式动画行绑定后才跳过
该补项。保留原始编辑器列表及工具架、工作区引用。Hypergraph 的图式关系编辑超出
大纲树能力，已有 Windows → Outliner，不追加同一入口。

待验用例 window_sequencer 核对两个菜单的行身份，实调热盒分发后观察单个新窗口、
原视区和原有序列数据，关闭自己创建的窗口。真实鼠标释放、拖入工具架与跨屏显示另验。

# 工作区 · 建模 - 专家

Maya 2026 resources/workspaces/Modeling_-_Expert.json 使用 modelingMenuSet 与 Polygons 工具架。MainPane、HelpLine、CommandLine 打开，StatusLine、Shelf、ToolBox、Outliner、NEXDockControl、AttributeEditor、TimeSlider、CutView、RangeSlider 关闭。标准版则打开状态行、工具架、工具箱和右侧面板。

新增 MODELING_EXPERT 预设。复用原生工作区的单个 3D 视图区，保留原生视图标题和工具标题、主菜单、工作区下拉、命令和帮助。使用新工作区已有 axismeld_hidden_bars 中 STATUS 与 SHELF 两位，保留多边形建模工具架作为再次显示时的活动页。没有左侧工具箱、大纲、底部时间轴或右栏占位。视图区 T 栏默认关闭。可由窗口菜单、热盒、右上角直接回到标准或此前工作区。

复用现有 PRESET 及本次会话菜单集选项。与雕刻预设共享进入前的固定场景与模式检查。仅初次创建或显式重置时生成默认布局，重复进入使用该窗口的已有实例，保留用户调整。无全屏切换、无新场景、无偏好写入，不另设退出键。当前视角与布局按工作区分别保留，不承诺将原页视角复制到新页。

待验在编辑模式进入，核对活动项、所选点、单视图区、隐藏栏与可用的返回路径，切回后再次进入应复用同一工作区并保留用户调整。

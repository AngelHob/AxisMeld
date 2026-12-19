# R316 · 视区菜单标题中键复用

Autodesk [Select menu items](https://help.autodesk.com/cloudhelp/2019/ENU/Maya-Basics/files/GUID-E3B08515-DBF6-43CD-8274-91ED4F0D3C3B.htm) 的面板菜单中键面向勾选与单选。沿用当前视区的原生属性和已有菜单命令，无新增按钮、全局设置、场景写入或持久化。标题只标记 panel.shading、panel.lighting 和 panel.show。View 的紧凑菜单另有宿主，Renderer 会改场景引擎，Panels 包含窗口和布局操作，均不在本批范围。

标题携带 axismeld_repeat_menu、axismeld_repeat_name、axismeld_repeat_token。可复用行单独携带 axismeld_repeat_panel、axismeld_repeat_action、axismeld_repeat_token。令牌由 menubar_runtime 捕获，仅真实来源区域可用。记录和 MMB 事件由外层持有，取消、失败、无变化不发布新记录。重放前读取 next_action，成功后才保存反向值。布尔项保持同一标识，单选项记录绘制时的旧值，后续在当前值与旧值间切换。禁止通过中键启动渲染模式。

Show 复用既有视口过滤、表面控制点、原点和手柄设置，保留原开关和各自门控；排除预设、All/None、拍屏、隔离与批量替换。Shading 复用当前视图的线框叠加、透视、背面剔除等显示动作。Lighting 复用实体光照、阴影、现用预览的灯光和世界设置，重新判断显示模式。只接受预定义白名单，不解释任意 RNA 路径、操作器或脚本。

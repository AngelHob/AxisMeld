# 按住 L 临时保持曲线控制折线长度

Maya 2026 [Curves → Lock Length](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Modeling/files/GUID-44AC128C-47DC-4751-8457-22CE823B6F97.htm) 支持按住小写 L 临时锁定。AxisMeld 以 industry_compatible_data.py 为底，Curve 的选相连是 Ctrl+L。保留此键和 Blender 原生布局的 L；不加轻点命令，不改用户配置。

仅在 AxisMeld Maya 键图、布局、3D 主视区与唯一活动开放传统 NURBS 编辑对象中，追加 Curve 的裸 L 按下项。让出预设已有的同键、个人组合及相关生效键图中的冲突，忽略重复按下。延用临时 Tweak 方式，无独立模态、计时器或对象标志。按住状态跟随窗口，绑定来源视区、区域、编辑对象及曲线身份，不跨窗口。松开 L、Esc、窗口失焦在模态处理前清理，离开来源视区也作废。不会把新状态写入场景。

变换创建端在普通移动、旋转、缩放、轨迹球开始时只读取一次 axismeld_hull_length_held(C)，与持久设置取或，具体几何适用限制及撤销沿用主线。松开 L 不改变已开始的变换，也不要求持久开关改变。按键期间不修改工具，不主动发起变换。待验裸 L + W/E/R、先松 L 再结束、同键改绑、Ctrl+L、跨区、失焦及新操作。

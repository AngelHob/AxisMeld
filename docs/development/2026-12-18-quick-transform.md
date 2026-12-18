# 状态行数值变换

基线 a1c0c9e114f。本机 Maya 2026 scripts/startup/statusLine.mel 的绝对、相对模式有 X、Y、Z 三个文本框。任一回车触发 numericalInputChangeCommand.mel，统一读取、按当前工具选择命令，提交后清空。常规 W/E/R 仅传非空轴。编辑枢轴、对称、其他工具上下文和组件不在本次范围。

| 工具 | 输入和适配 |
|---|---|
| W | [move](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/move.html) 绝对移动用旋转中心，相对移动用世界增量。限无父级和增量的 Blender 对象原点，输入 Blender 单位 |
| E | [rotate](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/rotate.html) 输入度。限 XYZ 欧拉。相对模式没有 -euler，世界增量左乘原方向。未填轴的增量为零，合成后可能涉及多个通道，任何被锁通道变化均拒绝 |
| R | [scale](https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/scale.html) 按本机命令实测，绝对值替换所填轴比例，相对值按倍率叠加。未填写的轴保持原值 |

调用方在原始 VIEW_3D 的 WINDOW 上下文执行。仅支持一个当前选中且可编辑的本地活动对象。拒绝动画、约束、刚体、自动关键帧和特殊变换选项。读取当前工作区工具，不切换工具。遵循 channel_actions 的锁定字段和原生 RNA 属性，先验全部输入再写一次原生向量，不通过交互变换引入吸附、比例编辑或隐式关键帧。没有实际变化时不推撤销。外层操作器只设 UNDO，不用 REGISTER，提交前应复核开始输入时的窗口、视区、工具、模式及对象身份，防止把旧输入交给新目标。

接口为 tool(context)、available(context, mode=None) 和 apply(context, mode, values)。工具返回 MOVE、ROTATE、SCALE 或空字符串。模式用 ABS、REL。后者接收三个文本，返回是否有变化，不可写或输入不合法抛 ValueError。Q 在物体模式下走脚本所定义的默认移动。用 Blender 原生坐标轴和单位，非 Maya 轴向转换。验收建议覆盖非零起点、部分空轴、显式零、角度合成与锁定、工具或选区中途变化、回车单步撤销及取消无写入。后端不安装按键、回调或 UI。

# Maya 多切割中复制的合并验收

## 复跑

- 离线执行 python -I -B -X utf8 axismeld_maya_knife_check.py hover01 unrelated01 repeat01 cancel01，传入四份已有目录。每项独立给出 evidence 和 process.valid。返回 0 须全部正常退出且证据成立，2 表示操作成立但至少一次进程未验证或无效，1 表示存在不符合操作预期的输入。
- 新观察用 python -I -B -X utf8 axismeld_maya_knife_duplicate.py --maya <maya.exe> --fixtures <仓库 tests/python> --output <全新目录> --cut-face --finish-after。去掉 --cut-face 对应无关原面。连续复制或取消附加 --scenario repeat 或 --scenario cancel，均隐含 --finish-after。沿用独立桌面与临时配置，不操作现有窗口，不确认安全提示。

保留无参数场景的原有流程，即 Ctrl+D 后先撤销，再视工具状态决定是否 Q。未指定 --finish-after 的普通试验不作为先提交后撤销的通过证据。--control 仍在复制前 Q，需单独传核验器 --expect control。--exact-edge 仅影响选中目标时的投影。默认 --expect direct 接受三种直接复制，--expect single、repeat、cancel 可限定单项。控制组为独立假设，没有此组实测通过结论。

## 边界

复核三次点击与命令、Qt 悬停、选择模式、原始 UUID、每个新增 transform 和 shape 的唯一性与存续、全部可见网格的世界坐标、有向面环及端点、截图 SHA256 和日志一致性。过滤 intermediate。Q 提交仅改原件，两种起始选区均清空，重复时两件都未切。Esc 取消时两件均未切，原选区与工具保留，撤销一次后再 Q 仍未切。单次撤销必须恢复初始原件和选择并清空撤销队列。旧 SlicePoint 对照不可通过。

历史记录来自 stage-hover 的 1f813f4c9dfd81fcfa48b7822a139bf0388027901ae4ea76a07805b6f03f45b8 和 stage-edges 的 17acf669662b1f2fc422b603ff765c997444597276b66b59e79e01f415303ce2。输出原驱动摘要，不强制历史二进制或脚本在场。旧证据的按键按原脚本和阶段命令核对，新脚本额外记录实际向 QtTest 请求的按键和修饰键。二者均不证明实体键盘事件。摘要用于对应文件，不是来源认证。退出校验与动作结论分开，原四份退出状态如实保留。

# Maya 2026.2 面隔离中的 Ctrl+D

## 已有证据

- isolation-20261217/panel02/events.jsonl 的两个模型面板首次开启时都显示 Auto Load New Objects 勾选、Auto Load Selected Objects 未勾选。主窗关闭自动加载新对象后，CreatedOff 只在副窗过滤列表；主窗重新开启后 CreatedOn 两窗都有。这里调用 cmds.duplicate('SampleC') 的 CopyOff 和 CopyOn 均没有出现在当步过滤列表中，没有检查视窗集合节点或截图。不能拿新建命令的结果代替 Ctrl+D。
- duplicate-command-20261218/panel04 记录真实 Ctrl+D、Duplicate 撤销项和独立的 Panel1 网格，原 Panel.f[0] 仍被选中。没有面隔离及画面证据。命令回调中的 direct 都为 false，只说明命令文本含 duplicate。
- maya-components-20261218/panel01 的 Patch.f[7] 单面隔离有面板集合、过滤列表及 face.png；未在隔离中复制。三个独立观察不能拼成一项新结论。

## 增量实验

复用 axismeld_maya_isolate_panel 的隔离启动、桌面验证、Qt 菜单操作和退出记录。使用新建独立工程、独立偏好和工厂空场景，不打开源文件。两个正视图均以 View Selected 隔离同一三面平面的中间面。按实测记录首次两个面板自动项，不把默认值写成断言。保持自动加载选中物体关闭。默认只跑一进程。依次以主窗默认、主窗关闭而副窗开启、副窗开启且主窗关闭为触发条件，可单独选择用例。每次重新选择同一原面，只给焦点视窗 Qt Ctrl+D，不用菜单或 duplicate 命令补偿。前轮保留，不拿累计总数判断，按新增的 UUID 区分。

每步分开记录选择、模式、高亮、焦点、Duplicate 命令回调和撤销项、网格标识、面板 viewObjects 的集合节点及展开成员、filteredObjectList。先记录按键后原位状态，再将已证实新增的整物体沿 X 轴错开，原面位于 -2，三个副本依次在 2、-6、6。平面三格宽 3；须按两个视窗的 PNG 核对各副本是整物体、仅中间面还是没有画面。单列移位和切换焦点后的面板状态；成员或过滤列表不能证明像素。若未收到快捷键、没有独立新增或截图失败，保留证据并标未完成。只把动作与证据齐全称为 observed，不强制 Maya 的具体显示行为。正常退出与未知模态提示另计，禁止自动确认。

从仓库根目录运行 `python -B tests/python/axismeld_maya_duplicate_isolate.py --maya <maya.exe> --fixtures tests/python --output <全新目录>`。按需追加 `--trial default`、`--trial off` 或 `--trial other`。禁止向既有 Maya 注入或对用户偏好运行。

## 同场景对照

第一轮两个面板的过滤成员均为 Patch.f[1]，收到两个含 duplicate 的命令回调，按键后没有新增网格和撤销项。此时既可能是隔离本身的结果，也可能是场景或触发问题。后续同时记下变换节点、撤销是否启用、命令文本片段和 Maya 的命令反馈。若场景和撤销项完全不变，记录未变化并继续，不能标为成功复制。最后从视窗菜单依次退出两个面板的隔离，再次选同一面并按 Ctrl+D。只有未隔离的同场景对照真的新增完整副本且有独立 Duplicate 撤销项，才接受隔离组的无变化为对照观察。不得回退到其他命令。

第二轮关闭主窗自动加载后出现了完整独立的新网格，两个面板的过滤集合同时新增副本的中间面。Maya 在 DAG 节点创建后执行面板自动加载回调，因而最上方撤销项可为 isolateSelectAutoAddCallback。验证区分资源查询、真实 duplicate -rr 命令或错误、独立 UUID 和实际视图。首次按键无变化且明确反馈无可复制对象时，保持开关不动，单独重试一次，保留原记录。其他场景不自动重试。测试独立进程结束时若弹校验框，保留动作记录并单列未正常退出。

两窗都关闭“自动加载新对象”的独立条件在 X 为 -2、Y 为 3 时抓图，便于和下方原件及其他副本区分。最后的未隔离对照放在 X 为 2、Y 为 3。

## Maya 2026.2 结果

首次触发出现 “No object(s) to duplicate”，没有新网格。保持面板和自动加载设置再按一次成功。随后主窗关闭、副窗开启，两侧各触发一次，再关闭两侧各自的自动加载后继续在主窗复制。四次都产生独立的三面网格，选区仍为原件面 1。两个面板的 viewObjects 展开成员及 filteredObjectList 都逐次增加副本的面 1。把四个副本分别移开后检查截图，只见各自中间一面。只要仍有自动加载回调，栈顶记录为 isolateSelectAutoAddCallback，双关后为 Duplicate。退出两侧隔离的最后一组对照增加第五个独立网格，栈顶为 Duplicate。结论仅覆盖此配置与工程。动作记录写完后退出时出现 UserSetup Checksum 对话框，不代替用户操作，退出未通过。

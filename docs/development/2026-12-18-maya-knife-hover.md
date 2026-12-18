# Maya 2026.2 Multi-Cut 视口悬停取证

版本基于 direct03 的 stage 脚本 F5FF681AF01898809E43629F362E8DD715920AB4DCB48603781E39628E53C226。两个既有实例三次点击都记录 dR_multiCutSlicePointCmd，Ctrl+D 后两个 7/7/2。direct02 选独立三角面，1317×714 视口的左右落点 (365,356) 与 (951,356) 和旧 case02 的 mtkCutPoint 两点对照相同。direct03 改选四边面并内缩至 (367,356) 与 (949,356)，复制后 Q 得到一张 9/10/3 与一张 7/7/2。此前没有事件投递记录，仅凭投影与命令无法判定是否悬停。

沿用原脚本及私有启动条件。重现 case02 在激活工具前移到视口中心的一步。仅在本次模型视窗控件安装被动 eventFilter，始终放行，完成或异常后移除。每个落点先等原 Test.mouseMove 180 ms，单独计数此窗口内到达同一像素且无按钮的 MouseMove。随后用随 Maya 安装的 PySide6.QtGui.QMouseEvent 七参数重载，沿面内偏移处、目标处发两个无按钮 MouseMove，分别填控件、窗口、全局坐标，不操作系统指针。按、放仍走 QtTest。事件记录 local/global、buttons、spontaneous、分段和时间。没有观察到明确目标事件、按放错位或过滤器异常时停止。投递只证明 Qt 层经过过滤器，不能单独证明 Maya 工具使用了事件或识别为切割。每步须结合命令、预览截图、Q 提交后的拓扑、面环与撤销记录。若需要拆开暖场与事件原因需另外对照。

从仓库 tests/python 取原公共夹具，命令沿用 axismeld_maya_knife_duplicate.py --maya <maya.exe> --fixtures <夹具目录> --output <新目录> --cut-face --finish-after。与 direct03 同点位，同一实例即可比较 QTest 等待段和显式投递段。加 --exact-edge 仅取消选中四边面时的内缩。省略 --cut-face 仍选三角面且使用 direct02 坐标。每次只运行一例。保留 progress.json、events.jsonl、result.json 及截图，不连接现有工程，不改安全校验、不响应弹窗。
仅当视口未开 mouseTracking 时，在显式投递段临时开启当前控件的跟踪，记录原值并在点击前还原。原 QTest 探测不改变跟踪状态。


## 实机结果

hover01 的五个旧 testHits 均为 0，明确送到控件的 target.hits 每次均为 1。命令日志出现三条 dR_multiCutPointCmd，Ctrl+D 的 duplicate 产生不同的 transform 与 shape。原件和副本当时均为 7 点 7 边 2 面。Q 后原件的 polySplit 产生 10 点 11 边 3 面，副本未切，选区为空。一次 Ctrl+Z 回到一件 7/7/2，原来的四边面仍选中。对照另一次 cancel01，Esc 后原件和副本均未切，保留原面选择，一次撤销移除副本。九张截图和几何检查详见[离线复核器](2026-12-18-maya-knife-check.md)。独立 Maya 退出停在 UserSetup Checksum 提示，进程超时，未修改校验设置。这里只记录按键和几何，不计作正常进程退出。

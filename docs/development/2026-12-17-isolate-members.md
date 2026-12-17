# Maya 隔离选择书签的对象集成员与持久化

接续 [隔离书签菜单实测](2026-12-15-isolate-bookmarks.md)。Maya 2026.2 自带 createModelPanelMenu.mel 的菜单调用 createBookmark，传入 bookmarkModelView。createBookmark.mel 先从 modelEditor 的 viewObjects 集合或主列表连接取得对象，然后执行带指定 text 的 sets。没有对象时正常菜单创建路径只给警告。已有空书签的可见性有前次 UI 证据。本次只构造同类原生 objectSet 与 gCharacterSet 对照，另建空集作为数据试验。后台不调用面板、菜单或相机，不据此推断点击、过滤显示、书签排列或快捷键。

## 场景和观测

在 Maya standalone 2026.2 中新建独立场景。主对象与稳定对象分别加入相同成员的隔离书签和快速集，另有仅主对象、仅待删除对象、初始为空、预先存在的稳定书签与普通用户集等对照。所有目标均为 transform。沿同一场景依次执行默认 duplicate、默认 instance、重命名主对象、换父级、建立同短名或原路径的无关替身、删除原主对象、删除单成员组中的对象。没有人为将新对象加入原集合。保留复制对象、实例、替身和未编辑集供核查。

每个阶段记下集合类型、标记、UUID、原生 sets 查询、MItSelectionList 完整 DAG 路径、成员 UUID 及实际展开选择。另记录变换本身和下属 mesh 的 UUID，分开判断形状共享和集合成员。以 UUID 判定身份，禁止按短名称猜测。既有书签与普通对照的身份、成员均须原样保留。复制、实例或删除带来的成员变化是观测结果，禁止把预想语义硬编码为测量。初始空组、删除最后成员后仍为空或节点消失分别记录。

## 复跑

运行 python -B tests/python/axismeld_maya_isolate_members.py --mayapy "C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe" --output <新目录>。可用 --fixtures 指向含 axismeld_monitor_runner.py 和 axismeld_maya_merge.py 的目录。仅使用本机 Maya 2026.2、临时配置与 Windows 私有桌面。禁用自动加载、用户启动脚本和工程脚本节点，不访问用户工程。seed 进程生成八个阶段各自的 ma 和 mb。ma、mb 两个全新进程分别逐一重开，比较集合成员、角色 UUID、对象路径、形状与展开选择，并检查工程散列未变。

result.json 的 passed 仅表示后台夹具和重开完整一致。observations 逐阶段列出对象角色、两个标记的差异、是否保留集合及 UUID。每个进程的同名 JSON 包含原生查询和路径证据。若重开有差异，保留原始数据和错误日志。模型面板 UI 沿用 2026-12-15 的独立结论。

## Maya 2026.2 后台结果

主线程在 maya-isolation01 完成实测，API 20260200。seed、ma、mb 的返回码均为 0，前台采样均为 0，分别取得 221、217、218 个监控样本。脚本 SHA256 为 2aa337cd3a4d6763482fda49c739d952947d2bd0bde98f99530bf53fb0f2c6f6。八个阶段各保存两种格式，16 个文件重开时集合节点和所有存活成员 UUID、路径、查询及选择与保存前一致。以下结果仅适用于这批 transform 成员及默认命令。

1. 默认 duplicate 创建新变换和新形状。主对象原有的单成员与双成员书签都自动加入该副本。默认 instance 产生新变换，但形状 UUID 与原件相同，两个书签均未加入这个实例。共享形状不能代替集合成员身份。
2. 原对象改名、移到另一父级后，变换 UUID 与书签成员关系保持。另建同短名对象和复用原路径的对象，各有自己的 UUID，都未加入旧书签。删除原件后，独立副本仍在原书签内，实例和两个替身没有接替原件。
3. 仅含待删物体的 BookmarkLast 在删除最后一个成员后节点本身消失。预先显式创建的空 BookmarkEmpty 则始终存在，成员为空，UUID 未变。不能把删除最后成员和创建空集视为同一行为。既有书签 Preexisting 与普通 PlainSet 全程未变。
4. 四对 bookmarkModelView 与 gCharacterSet 对照在八阶段共 32 次比较中，节点存在性与成员身份全部一致。展开选择与存活集实际成员一致。这些记录不证明模型面板正在隔离、实时可见物体、书签点击时如何应用、菜单顺序、关闭隔离时的行为，也未在本轮重测任何界面。

可在复测输出的 result.json 核对 observations、stages、files。各阶段原始节点证据见同目录 seed、ma、mb 子目录的 initial.json 至 deleteLast.json。

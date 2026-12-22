# 0.1.2 试用反馈 · Common 面板

已对照 #5–9、#20 原文和五张截图。修改限定于 Maya Common，保留 Blender 原生入口和自定义配置。

- #5 层菜单与右键都先在原面板解析选中路径，删除计划和提交各自切回相同的实时来源视口。原来 Properties 直接调用仅接受 VIEW_3D 的预检，普通集合也被拒绝。沿用原生预检、确认前后快照、整批拒绝和单次撤销。明确子层、共享、保护、模式和视口限制，不推断用户的具体操作。
- #6 原有底板只混合 16% 黑色。全高 Display 底板增强明暗差，并画出四边。跟随主题和缩放，保留原行颜色与点击范围，不改动画页。
- #7 已有左键和中键按下、等待释放与取消路径，之前实窗验证仅限手柄到手柄。无高亮时 handle_button_over 只处理移动和显式打开，快速按下可能未进入拖动。在普通悬停状态按键时只对启用的 Common 点阵重新命中，保留正在编辑或拖动的控件。原落点只认名称按钮和点阵，空白、色块或按钮上的释放被忽略，邻行中线也可能算作原位置。扩展到同级完整集合卡片，显示横向插入线，中线按拖动方向处理。保留跨父级拒绝、组移动、显示顺序与数据顺序分离。禁用时给出原因。
- #8 搜索和操纵器无间隔，另一侧有可伸缩占位。统一搜索、三个按钮和下拉的间距，伸缩空间留给搜索。保留窄窗速度图标、提示与行为。
- #9 Common 自动命名在截图宽度原会切到缩写。改用已有双语全称，给最长名称留足空间，保留显式命名偏好、锁、动画及数值编辑。
- #20 Common 网格编辑模式跳过顶点数据折叠栏，保留 Component Transform、其它组件类型及传统侧栏。

验证用工厂场景，扩充 axismeld_outliner_flow.py、axismeld_common_header_test.py。检查删除确认和失效、成员保留、手柄拖至整行、左中键和原生顺序。实窗与重编由主线串行执行。人工记录保持。

## #5 键盘入口与保护

旧版只有 Layers 与名称右键调用删除复核。为已选行增加无修饰 Delete。仅限 Common 正文当前悬停在已选集合名称、原操作可用且没有匹配的可用原生、用户或插件键位时。菜单、输入框、拖动、重复按键不接管。只打开相同的批量确认框，保留原来的菜单选择快照和确认时的复核。另测同一集合跨场景、确认后成员变动与取消。

## 检查与复跑

- Python 五套共 37 项通过。axismeld_common_header_test 5 项、axismeld_outliner_flow_test 5 项、axismeld_channel_actions_test 19 项、axismeld_channel_editors_test 4 项、axismeld_channel_targets_test 4 项。9 个本批 Python 文件编译检查和 git diff --check 通过。额外用替身上下文执行真实 review_layers.execute，验证来源缺失、换场景、换视图层、计划过期时零提交，正常时仅在来源提交一次并回到宿主。此项没有调用原生删除。
- 预设手动顺序。按名称排序时点阵改为字母图标，提示从 Options 选择 Manual Order。同级不足两行时提示缺少可见同级。显示顺序不改动实际集合树。
- 原生代码由主线统一重编并串行实测。下列实窗检查需全新输出目录。隔离副本应同时更新原生程序与脚本。首个脚本使用 1440×900 和空的个人配置，无需额外传工厂启动参数。

~~~powershell
python -B tests/python/axismeld_outliner_flow.py --blender $program --output $flow
python -B tests/python/axismeld_channel_label_group.py --blender $program --output $channels
~~~

前者还检查已选名上 Delete 发起确认、插件同键优先、Shift 与无选择、Esc 无损、空层与非空层确认、改名及改成员后快照失效、同场景多路径与跨场景保护、左右方向拖动、整行插入落点、相机状态保持和双视口隔离。复核 en_US.png、zh_HANS.png、common-drop.png、common-vertices.png，确认间距、全称、锁列、底板、插入线及组件变换位置。待实窗通过后再记录结果，保留人工验收。

实窗第一轮 common1 的 outliner_flow 和 channel_label_group 已完成。复核截图发现列表面板遮住了框线上半段，且插入线仅为 UI 区域绘制。改为底板先画、四边框在面板之后画，并让存在通道面板的窗口区域进入同一插入线绘制入口。下一轮再复核截图。

第二轮 common2/01-outliner_flow 通过。实际 1440×900 common-drop.png 中左右边界在 x=1177 和 1402，y=676 至 773 连续可见，插入线在 y=743–744 出现。en_US.png 也已确认有首行和空白区两段侧框。

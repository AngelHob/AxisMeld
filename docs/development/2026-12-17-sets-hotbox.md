# 空格热盒的集合入口 · 2026-12-17

Maya 2026 的 ModCreateMenu.mel、buildSelectMenu.mel 与 WindowMenu.mel 将快速创建、按名称选择、关系编辑分在三个位置。AxisMeld 沿用现有菜单树，只在热盒快照副本启用入口。普通 Set 继续调用 object.create_collection，保留参数占位、分区和现有原生界面。

- Create → Sets → Quick Select Set 使用 sets.quick_create。对象与编辑网格调用原有新建对话框，姿态使用 pose.selection_set_add_and_assign。
- Select → Quick Select Sets 保留原菜单身份，使已有中央按键映射继续有效。只增加一行固定的 sets.quick_select，点击后打开当前主菜单的动态列表或原生 POSE_MT_selection_sets_select。用户名称与选择集令牌不进入热盒 JSON。
- Windows → Relationship Editors → Sets 使用 sets.editor，在对象及编辑网格模式调用 axismeld.set_editor。普通姿态操作继续由 Blender 处理。
- Python 和原生解析器只接纳上述三个固定命令，不接受参数后缀或自由操作器名。沿用先关闭热盒再派发的机制，不记录历史。实际执行时重新检查键位、区域、模式和可写条件，在原有操作器调用时获取来源，不把来源令牌放进可保存配置。
- 只改运行时命令和原生白名单，不修改生成目录、方向布局或触发手势。静态检查覆盖目录副本、中央菜单 ID、禁用模式、来源及历史。原生解析、窗口释放、撤销、姿态和双语显示需分开验收。

## 独立窗口回放

使用独立 Windows 桌面、离线临时配置及尚不存在的输出目录。直接从运行件读取自然菜单快照，按原生几何夹具推算行位置，模拟 Space、鼠标按下、悬停子菜单及松开。观测器原样转调运行时派发，不允许直接派发代替热盒点击。

- 通过既有操作器创建带特殊名称的对象和组件样本。取消热盒创建对话框，核对没有误写。关系编辑器按需显示 3D 侧栏，验证其可见、实际宽度和 Sets 活动页，再用同一操作器的 CLOSE 恢复。此处不验证编辑器内部增删。
- 对象和编辑网格模式各实测三次 Space 路径，选择入口发送数字 1 核对恢复的对象和顶点。姿态另测 Python 派发和原生创建、菜单选骨，日志明确标记为 direct。view3d_axismeld_hotbox.cc 的 invoke 分支规定姿态与编辑骨架保留原有 Space 处理，只接管持键工具，本轮不改变这个限制。复测原有普通集合命令的目录绑定，未执行普通集合链接。
- 输出 events.log、result.json 和各次弹窗截图。退出码、结束标记、前台采样、命令历史和业务状态均需通过。截图不替代视觉验收。脚本使用英文菜单坐标，不代表物理鼠标或中文窗口实测。

~~~powershell
python -B tests/python/axismeld_hotbox_sets.py --blender $candidate --output $fresh
~~~

## 复跑记录

隔离窗口 hb01 已通过对象三项，刚切换到编辑网格时首次创建没有派发。原日志缺少松键前的模态与悬停证据，未能唯一确认原因。原生热盒在存在 UI 处理器时可能让出按键。测试调整为切换后先等待布局稳定，每轮按当前区域重算中心并清理夹具父项缓存，记录 OPEN、HOVER 与悬停截图，保留原派发和状态断言。没有改动运行时来绕过失败。

hb02 的 events.log 与 result.json 记录 6 次对象和网格的实际 Space 路径及 2 次姿态直接派发全部通过。退出码 0，1350 个窗口采样未占用前台。网格创建在与首轮相同的目标行位置成功派发。此次只证明稳定后操作成功，未验证切换后立即按下 Space 的交互。

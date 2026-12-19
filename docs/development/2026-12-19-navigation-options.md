# View · Camera Tools 单次导航选项

Maya 2026 的 others/createModelPanelMenu.mel 用“激活工具，再打开工具设置”处理选项格。tumbleValues、trackValues、dollyValues 和 rollValues 包含拖动倍率、兴趣点、按几何平移、正交等选项。AxisMeld 的正文由 view3d_axismeld_hotbox_drag.hh 分发到原生连续工具。Blender 无这组完整的逐窗拖动设置，不能覆盖全局偏好冒充单独设置。

方块仅提供明确标名的一次性原生导航。确认前不改变视图，取消无写入。不更改连续工具、项目摄影机、焦距或全局偏好。不提供拖动倍率、自动设置枢轴、跟踪几何、正交约束或持久的工具参数。

- Tumble 用 view_orbit 选择左、右、上、下及步进角度。Roll 用 view_roll 的 ANGLE 有符号角。枢轴沿用 Blender。
- Track 用 view_pan 的四向固定一步。Dolly 用 dolly 原生 delta 的正负号，沿当前视线向前或向后一步。不把步数或方向称为速度。
- Zoom 用 zoom_border 的矩形和 zoom_out 参数。以当前视区中心为准，指定保留的宽高百分比，依赖框内实际深度。不启动第二轮鼠标手势。与场景摄影机 2D 平移缩放无关。

热盒先等待松键，菜单沿用明确的来源视区。只支持物体模式的单一、未锁定自由透视视区。弹出时固定窗口、工作区、屏幕、场景、视层、区域、空间及观察姿态，确认时按原令牌恢复上下文。参数只交给对应的原生操作器，不压入场景撤销栈。

待验重复操作、正负方向、空白无深度、取消、变更来源和正文连续拖动。开发期间不执行验证。

## Walk Tool · 行走导航首选项（全局）

Maya createModelPanelMenu.mel 第 1854–1861、2130–2137 行在选项格先启动 WalkTool 再显示设置。此处保留正文启动行走，view.walk.options 仅在同样可用的来源视区打开原生 wm.call_panel 浮层，避免设置期间接管鼠标。与前述单步对话框分开，关闭浮层不撤销已调节的值。

复用 space_userpref.py 的行走及重力控件，绑定 preferences.inputs.walk_navigation。直接绘制两组原生内容，不受首选项页面按默认导航方式折叠的限制，也不改 navigation_mode。重力关闭时禁用视高和跳高。view3d_navigate_walk.cc 在启动行走时读取这些设置。明确提示所有窗口共享、用户调整立即修改首选项、下次启动行走时使用。打开不赋值，不调用偏好保存，后续持久化沿用 Blender 自身的首选项保存策略。

待验默认导航为 Fly 时打开不切换、未调整即关闭、重力联动、跨窗口下次启动行走及原五项单步操作。

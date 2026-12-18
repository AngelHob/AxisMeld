# 视窗 HUD 的粒子计数与大写锁定

Maya 2026 startup/initHUD.mel 用 capsLock 预设与 getParticleCount()。initHUDScripts.mel 的粒子值是全场景和选中物体下的粒子数。AxisMeld 已经显示帧率、时间码、焦距、对称和选择详细信息，此次只补两个仍为空的开关。

- Particle Count 改标“粒子数量（活动系统）”。以活动物体的 psys_get_current 取实际当前系统，再以 psys_eval_get 对应到现有依赖图，在一行内显示父粒子和子粒子数组数量。无对应系统用横线，数组为零显示 0。只统计现有 Blender 粒子系统的数据，不承诺存活或实际可见数量，不合计其他物体、点云或几何节点。
- Caps Lock 限 Windows。在视图自然重绘时读当前消息线程的 GetKeyState(VK_CAPITAL) 低位，不读取文字或拦截按键。单独翻转按键未触发重绘时要等下一次视图刷新。其他平台不开放。

沿用原生 draw_axismeld_readouts 与可见矩形内的行高、截断及四视图分派，既有行在前。HUD 的第 6、7 位仅在当前视窗会话有效，默认关闭，无新增定时器或绘制处理器。旧程序若 RNA 上限为 63，保持两项不可用，避免超出上限后被夹成其他选项。菜单与热盒沿用 viewport_hud.COMMANDS 和统一状态，需同步原生热盒许可。

待统一验收时关注多系统切换、无活动物体、毛发与发射器、大小写切换后的重绘、四视图、短窗截断、关闭文字后取消、兼容布局与旧程序。

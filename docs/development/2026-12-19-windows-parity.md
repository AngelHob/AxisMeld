# Windows 菜单与热盒的窗口定位

Maya 2026 startup/WindowMenu.mel 使用 AttributeEditor、OpenChannelsLayers、ToolSettingsWindow 和 RenderGlobalsWindow。当前工程前三项在顶栏与热盒已有统一 ID，但脱离侧栏后，menu_panel 直接拒绝。右上角按钮已有 _focus_existing，可通过原生面板编辑器按 sidebar_page 找回当前窗口族里唯一的对应页。设置编辑器、热键、面板、标记菜单、大纲、动画曲线和摄影表已有路由，保留。

只让 menubar_actions 中三个显式 Windows 导航动作进入找回分支。未脱离的页继续走原来只显示、锁定时只切已开页的方案。快捷工具选项、带设置的建模动作、上下文属性与东区开关不借机切走窗口。查询时只检查可用性，不执行导航。激活时重查目标，原生 screen_dock.cc 负责唯一性、同窗口族、场景、工作区、视图层、模态及折叠锁。失败不得另建或退回本地侧栏。热盒通过现有 _after_hotbox_release 等待释放，只捕获页常量，在原视区中复核仍是独立页，过期请求直接丢弃。

热盒 Windows → Rendering Editors → Render Settings 缺少与顶栏同一行的绑定。只允许固定父菜单、行 ID、RTC 与 properties.render 配对，无附加选项。沿用顶栏的未固定且无搜索的渲染属性页，找不到时按原有单独开窗保护创建。提交热盒命令时额外捕获候选属性区的窗口、屏幕、区域、可见区和活动空间身份，释放时若目标消失、切换、固定或搜索状态使解析结果变化，直接取消，不能降级新开窗口。等热盒释放后执行，不附加“新窗口”字样，不启动渲染，不改 File、Edit 或原有快捷键。

# 窗口 → 设置/首选项

以 e4995492e88 为准。主菜单与热盒共用既有 maya.common.windows.settings_preferences 下的四个精确叶项和同一份固定命令表。普通 PreferencesWindow 仍由 windows.preferences 直接调用 screen.userpref_show，当前工具架按钮和键位不变。四项均不加入快捷键和最近命令。未映射的菜单项维持原状。

| 叶项 | 现有功能 |
|---|---|
| hotkey_editor | screen.userpref_show，KEYMAP。仅打开键位映射，不改预设 |
| color_settings | 同上，THEMES。界面主题颜色，不是场景色彩管理 |
| plug_in_manager | 同上，ADDONS。管理已安装的 Blender 插件，不装载 Maya 插件 |
| shelf_editor | wm.call_menu 打开 AXISMELD_MT_shelf_items，沿用当前页、修订校验和既有编辑按钮，只在 AxisMeld 主工作区可用 |

screen_ops.cc:7408–7477 先定位 active_section，再按现有偏好显示设置打开。rna_userdef.cc:337、8198–8204 的界面回调只通知重绘。原生页签位置会变化，打开失败也可能已切页。无手动偏好写入、保存、下载、启用插件或新建工具架。工具架入口见 space_axismeld_shelf.py:434、560，判断与 shelf_edit.poll 相同。

两种目录都经过 maya_menu_catalog._binding。主菜单沿用 menubar_runtime 的窗口、屏幕、场景与视层令牌，不要求窗口必须含三维视图，不提供视区快捷键绑定。热盒沿用原预设与调用上下文，关闭后分派。Python 与 C++ 均限四个 ID 且要求对应原行，避免任意偏好参数、任意菜单名或跨行复用。公共模块不在导入时加载 bpy。不扩通用 adapter 与 CORE_COMMANDS。

已核对四个固定目标，实窗分别打开键位映射、主题、已安装插件页，工具架编辑菜单显示当前页、分隔符及逐项操作。离线配置不下载扩展。

# Alt+M 显示热盒菜单行

Maya 2026 的 startup/hotkeySetup.mel 第 322 行把 Alt+M 交给 NameComHotbox_DisplayRows。namedCommandSetup.mel 和 defaultRunTimeCommands.mel 将它解析为 FullHotboxDisplay，即 hotBox -dh。HotboxControlsMenu.mel 第 129 行的 Zones and Menu Rows 使用同一命令。重复按键保持该样式，既不打开热盒，也不全选或切换菜单集。

AxisMeld 的 hotbox.display_rows 只在 Maya 布局且原生主热盒可用的 3D 视窗执行。沿用 Controls 的 axismeld.hotbox_setting，将 style 设为 rows，下次打开热盒生效。已是 rows 时直接成功，避免重复写配置。保留用户选择的行（包括空列表）、专业行恢复记录、中心按钮、五区映射与顶部菜单集。沿用现有会话和用户差量保存策略，不新增配置字段，不在注册时写入。

公共键图仅向适用的 3D 视窗分派，保留个人改键和其他编辑器，例如序列编辑器原有的 Alt+M 取消静音。此命令不进入场景撤销。
